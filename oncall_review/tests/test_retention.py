"""Testes de retenção: exclusão (204/404), limpeza de 90 dias, falha segura e corrida."""

import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import OperationalError

from oncall_review.backend.db.database import Database
from oncall_review.backend.db.tables import ReviewSessionRow, metadata
from oncall_review.backend.domain.scenario import Verdict
from oncall_review.backend.errors import SessionNotFoundError
from oncall_review.backend.main import create_app
from oncall_review.backend.schemas import SubmitReviewRequest
from oncall_review.backend.services.game import ReviewGameService
from oncall_review.backend.services.retention import RETENTION_DAYS, RetentionService
from oncall_review.backend.services.scenario_loader import ScenarioLoader
from oncall_review.backend.services.scorer import ReviewScorer
from oncall_review.backend.settings import Settings


def _assert_no_session_rows(database: Database, session_id: str) -> None:
    """Confere que não sobrou linha da partida em nenhuma tabela do metadata."""
    with database.session() as db:
        for table in metadata.sorted_tables:
            if "session_id" in table.c:
                rows = db.execute(select(table).where(table.c.session_id == session_id)).all()
                assert rows == [], f"Sobrou linha em {table.name}"
            elif table.name == ReviewSessionRow.__tablename__:
                rows = db.execute(select(table).where(table.c.id == session_id)).all()
                assert rows == [], f"Sobrou linha em {table.name}"


def test_delete_session_returns_204_then_404_and_keeps_other_session(
    tmp_path: Path, frontend_dir: Path
):
    db_url = f"sqlite:///{tmp_path / 'review.db'}"
    settings = Settings(
        database_url=db_url,
        scenarios_dir=Path("oncall_review/scenarios"),
        frontend_dir=frontend_dir,
    )
    app = create_app(settings)
    database: Database = app.state.game.database

    with TestClient(app) as client:
        sid_a = client.post("/api/sessions", json={"scenario_id": "customer-order-history"}).json()[
            "session_id"
        ]
        sid_b = client.post("/api/sessions", json={"scenario_id": "customer-order-history"}).json()[
            "session_id"
        ]

        deleted = client.delete(f"/api/sessions/{sid_a}")
        assert deleted.status_code == 204
        assert deleted.content == b""

        assert client.get(f"/api/sessions/{sid_a}").status_code == 404
        second_delete = client.delete(f"/api/sessions/{sid_a}")
        assert second_delete.status_code == 404
        assert second_delete.json() == {"error": "Partida não encontrada."}

        _assert_no_session_rows(database, sid_a)

        # Outra partida permanece intacta.
        other = client.get(f"/api/sessions/{sid_b}")
        assert other.status_code == 200
        assert other.json()["session_id"] == sid_b


def test_cors_allows_delete_method(frontend_dir: Path):
    settings = Settings(
        database_url="sqlite://",
        scenarios_dir=Path("oncall_review/scenarios"),
        frontend_dir=frontend_dir,
        cors_origins=("https://example.com",),
    )
    with TestClient(create_app(settings)) as client:
        resp = client.options(
            "/api/sessions/abc",
            headers={
                "Origin": "https://example.com",
                "Access-Control-Request-Method": "DELETE",
            },
        )
        assert resp.status_code == 200
        allow_methods = resp.headers.get("access-control-allow-methods", "")
        assert "DELETE" in [m.strip() for m in allow_methods.split(",")]


def test_purge_expired_respects_90_day_boundary_sqlite(tmp_path: Path):
    assert RETENTION_DAYS == 90
    database = Database(f"sqlite:///{tmp_path / 'review.db'}")
    database.create_tables()
    retention = RetentionService(database)

    now = datetime(2026, 12, 28, 12, 0, 0, tzinfo=UTC)
    exact_90 = now - timedelta(days=90)
    expired = now - timedelta(days=90, seconds=1)

    with database.session() as db:
        db.add(
            ReviewSessionRow(
                id="exact-90", scenario_id="customer-order-history", created_at=exact_90
            )
        )
        db.add(
            ReviewSessionRow(
                id="expired-90", scenario_id="customer-order-history", created_at=expired
            )
        )
        db.commit()

    deleted_count = retention.purge_expired(now)
    assert deleted_count == 1

    with database.session() as db:
        assert db.get(ReviewSessionRow, "exact-90") is not None
        assert db.get(ReviewSessionRow, "expired-90") is None


def test_purge_runs_on_startup_and_before_create_session(tmp_path: Path, frontend_dir: Path):
    db_url = f"sqlite:///{tmp_path / 'review.db'}"
    database = Database(db_url)
    database.create_tables()
    old_time = datetime.now(UTC) - timedelta(days=91)
    with database.session() as db:
        db.add(
            ReviewSessionRow(
                id="old-startup", scenario_id="customer-order-history", created_at=old_time
            )
        )
        db.commit()

    settings = Settings(
        database_url=db_url,
        scenarios_dir=Path("oncall_review/scenarios"),
        frontend_dir=frontend_dir,
    )
    app = create_app(settings)
    with database.session() as db:
        assert db.get(ReviewSessionRow, "old-startup") is None

    # Agora insere outra partida expirada depois da subida e cria uma nova sessão via API.
    with database.session() as db:
        db.add(
            ReviewSessionRow(
                id="old-create", scenario_id="customer-order-history", created_at=old_time
            )
        )
        db.commit()

    with TestClient(app) as client:
        created = client.post("/api/sessions", json={"scenario_id": "customer-order-history"})
        assert created.status_code == 201

    with database.session() as db:
        assert db.get(ReviewSessionRow, "old-create") is None


def test_purge_failure_logs_without_ids_and_does_not_block_startup_or_create(
    tmp_path: Path, frontend_dir: Path, caplog: pytest.LogCaptureFixture
):
    db_url = f"sqlite:///{tmp_path / 'review.db'}"
    settings = Settings(
        database_url=db_url,
        scenarios_dir=Path("oncall_review/scenarios"),
        frontend_dir=frontend_dir,
    )
    caplog.set_level(logging.ERROR, logger="oncall_review.retention")

    def boom(*_args, **_kwargs):
        raise OperationalError("DELETE FROM review_sessions", {}, Exception("falha sintética"))

    with patch("oncall_review.backend.services.retention.delete", side_effect=boom):
        app = create_app(settings)
        with TestClient(app) as client:
            created = client.post("/api/sessions", json={"scenario_id": "customer-order-history"})
            assert created.status_code == 201
            sid = created.json()["session_id"]

    assert len(caplog.records) >= 2
    assert sid not in caplog.text
    assert "customer-order-history" not in caplog.text


def test_submit_race_with_deleted_session_returns_404_and_leaves_no_row(tmp_path: Path):
    database = Database(f"sqlite:///{tmp_path / 'review.db'}")
    database.create_tables()
    scenarios = ScenarioLoader(Path("oncall_review/scenarios")).load_all()
    retention = RetentionService(database)
    game = ReviewGameService(scenarios, database, ReviewScorer(), retention)
    sid = game.create_session("customer-order-history")

    # Simula a partida sendo apagada entre o SELECT inicial e o UPDATE atômico da submissão.
    original_score = game.scorer.score

    def delete_during_score(*args, **kwargs):
        result = original_score(*args, **kwargs)
        retention.delete(sid)
        return result

    with (
        patch.object(game.scorer, "score", side_effect=delete_during_score),
        pytest.raises(SessionNotFoundError),
    ):
        game.submit_review(sid, SubmitReviewRequest(verdict=Verdict.APPROVE, comments=[]))

    _assert_no_session_rows(database, sid)

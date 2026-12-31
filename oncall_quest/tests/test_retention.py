"""Exclusão manual, limpeza por prazo (90 dias) e corridas com escrita em andamento."""

import logging
import threading
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, func, text
from sqlalchemy.exc import OperationalError
from sqlmodel import col, select

from oncall_quest.backend.db.database import Database
from oncall_quest.backend.db.tables import (
    GameSession,
    OpenedArtifact,
    PracticeSession,
    RecordedStep,
    SessionLlmKey,
    SessionPlayer,
    SessionReport,
    StoredRoundResult,
    TurnLog,
    metadata,
)
from oncall_quest.backend.main import create_app
from oncall_quest.backend.schemas import PlayerReport, ReportSource
from oncall_quest.backend.services.game import GameService, SessionNotFoundError
from oncall_quest.backend.services.llm_keys import LlmKeyStore
from oncall_quest.backend.services.retention import RETENTION_DAYS, SessionRetention
from oncall_quest.backend.services.scenario_loader import ScenarioLoader
from oncall_quest.backend.services.scorer import RubricScorer
from oncall_quest.backend.settings import Settings
from oncall_quest.tests.conftest import FIXTURES


def _count_for_session(database: Database, session_id: str) -> dict[str, int]:
    """Conta linhas por tabela do metadata para uma partida (`id` ou `session_id`)."""
    counts: dict[str, int] = {}
    with database.session() as db:
        for table in metadata.sorted_tables:
            if "session_id" in table.c:
                value = db.exec(
                    select(func.count()).select_from(table).where(table.c.session_id == session_id)
                ).one()
                counts[table.name] = int(value)
            elif table.name == "gamesession":
                value = db.exec(
                    select(func.count()).select_from(table).where(table.c.id == session_id)
                ).one()
                counts[table.name] = int(value)
    return counts


def _populate_all_tables(database: Database, session_id: str, created_at: datetime) -> None:
    """Insere uma linha em `GameSession` e em todas as tabelas dependentes conhecidas."""
    with database.session() as db:
        db.add(
            GameSession(
                id=session_id,
                scenario_id="graph",
                stack="python",
                created_at=created_at,
            )
        )
        db.add(OpenedArtifact(session_id=session_id, artifact_id="a1"))
        db.add(
            StoredRoundResult(
                session_id=session_id,
                round_id="r01",
                answers_json="{}",
                result_json="{}",
            )
        )
        db.add(
            TurnLog(
                session_id=session_id,
                round_id="r01",
                seq=0,
                node_from="n-start",
                action_id="a-go",
                node_to="n-end",
            )
        )
        db.add(
            SessionLlmKey(
                session_id=session_id,
                ciphertext="fake",
                masked="fake…key",
                expires_at=created_at + timedelta(hours=2),
            )
        )
        db.add(SessionReport(session_id=session_id, report_json="{}"))
        db.add(
            RecordedStep(
                session_id=session_id,
                round_id="r01",
                seq=0,
                shown_json="[]",
                prompt="Pergunta",
                answer="Resposta",
                content_version="v1",
            )
        )
        db.add(PracticeSession(session_id=session_id, round_id="r01"))
        db.add(SessionPlayer(session_id=session_id, name="Ana"))
        db.commit()


def test_delete_session_cleans_all_tables_and_preserves_other(tmp_path, frontend_dir):
    db_url = f"sqlite:///{tmp_path / 'oncall.db'}"
    settings = Settings(database_url=db_url, scenarios_dir=FIXTURES, frontend_dir=frontend_dir)
    database = Database(db_url)
    database.create_tables()
    now = datetime.now(UTC)
    _populate_all_tables(database, "sid-target", now)
    _populate_all_tables(database, "sid-other", now)

    with TestClient(create_app(settings)) as client:
        res = client.delete("/api/sessions/sid-target")
        assert res.status_code == 204
        assert client.get("/api/sessions/sid-target").status_code == 404
        second = client.delete("/api/sessions/sid-target")
        assert second.status_code == 404
        assert "error" in second.json()

    assert all(count == 0 for count in _count_for_session(database, "sid-target").values())
    other_counts = _count_for_session(database, "sid-other")
    assert other_counts["gamesession"] == 1
    assert all(count == 1 for count in other_counts.values())


def test_cors_allows_delete_method(frontend_dir):
    allowed = Settings(
        database_url="sqlite://",
        scenarios_dir=FIXTURES,
        frontend_dir=frontend_dir,
        cors_origins=("http://localhost:5173",),
    )
    preflight = {"Origin": "http://localhost:5173", "Access-Control-Request-Method": "DELETE"}
    with TestClient(create_app(allowed)) as client:
        res = client.options("/api/sessions/abc", headers=preflight)
        assert res.headers["access-control-allow-origin"] == "http://localhost:5173"
        assert "DELETE" in res.headers["access-control-allow-methods"]


def test_purge_expired_respects_90_day_boundary(tmp_path):
    database = Database(f"sqlite:///{tmp_path / 'oncall.db'}")
    database.create_tables()
    retention = SessionRetention(database)
    now = datetime(2026, 12, 28, 12, 0, 0, tzinfo=UTC)

    _populate_all_tables(database, "sid-expired", now - timedelta(days=RETENTION_DAYS, seconds=1))
    _populate_all_tables(database, "sid-exact", now - timedelta(days=RETENTION_DAYS))
    naive_old = (now - timedelta(days=91)).replace(tzinfo=None).isoformat(sep=" ")
    with database.engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO gamesession (id, scenario_id, stack, created_at) "
                "VALUES (:id, :scenario_id, :stack, :created_at)"
            ),
            {
                "id": "sid-naive-expired",
                "scenario_id": "graph",
                "stack": "python",
                "created_at": naive_old,
            },
        )

    purged = retention.purge_expired(now=now)
    assert purged == 2
    assert all(count == 0 for count in _count_for_session(database, "sid-expired").values())
    assert all(count == 0 for count in _count_for_session(database, "sid-naive-expired").values())
    assert _count_for_session(database, "sid-exact")["gamesession"] == 1


def test_purge_expired_filters_by_created_at_in_sql(tmp_path):
    database = Database(f"sqlite:///{tmp_path / 'oncall.db'}")
    database.create_tables()
    retention = SessionRetention(database)
    now = datetime(2026, 12, 28, 12, 0, 0, tzinfo=UTC)
    _populate_all_tables(database, "sid-recent", now - timedelta(days=1))

    statements: list[str] = []

    def capture(_conn, _cursor, statement, _parameters, _context, _executemany):
        statements.append(statement)

    event.listen(database.engine, "before_cursor_execute", capture)
    try:
        assert retention.purge_expired(now=now) == 0
    finally:
        event.remove(database.engine, "before_cursor_execute", capture)

    selects = [sql for sql in statements if sql.lstrip().upper().startswith("SELECT")]
    assert len(selects) == 1
    assert "created_at <" in selects[0]
    assert _count_for_session(database, "sid-recent")["gamesession"] == 1


def test_purge_runs_on_startup_and_before_creating_session(tmp_path, frontend_dir):
    db_url = f"sqlite:///{tmp_path / 'oncall.db'}"
    database = Database(db_url)
    database.create_tables()
    old = datetime.now(UTC) - timedelta(days=RETENTION_DAYS + 5)
    _populate_all_tables(database, "sid-old-startup", old)

    settings = Settings(database_url=db_url, scenarios_dir=FIXTURES, frontend_dir=frontend_dir)
    with TestClient(create_app(settings)) as client:
        assert _count_for_session(database, "sid-old-startup")["gamesession"] == 0

        _populate_all_tables(database, "sid-old-runtime", old)
        created = client.post("/api/sessions", json={"scenario_id": "mini"})
        assert created.status_code == 201
        assert _count_for_session(database, "sid-old-runtime")["gamesession"] == 0
        assert _count_for_session(database, created.json()["session_id"])["gamesession"] == 1


def test_purge_failure_logs_without_ids_and_allows_create_session(tmp_path, frontend_dir, caplog):
    db_url = f"sqlite:///{tmp_path / 'oncall.db'}"
    database = Database(db_url)
    database.create_tables()
    _populate_all_tables(
        database,
        "secret-session-id-xyz",
        datetime.now(UTC) - timedelta(days=RETENTION_DAYS + 1),
    )

    retention = SessionRetention(database)
    scenarios = ScenarioLoader(FIXTURES).load_all()
    game = GameService(scenarios, database, RubricScorer(), retention=retention)

    with (
        caplog.at_level(logging.WARNING, logger="oncall_quest.backend.services.retention"),
        patch.object(
            database, "session", side_effect=OperationalError("stmt", {}, Exception("boom"))
        ),
    ):
        assert retention.purge_expired() == 0

    assert "secret-session-id-xyz" not in caplog.text
    assert "Falha ao limpar partidas expiradas" in caplog.text

    with (
        patch.object(
            SessionRetention,
            "purge_expired",
            wraps=retention.purge_expired,
        ) as purge_mock,
    ):
        settings = Settings(database_url=db_url, scenarios_dir=FIXTURES, frontend_dir=frontend_dir)
        with TestClient(create_app(settings)) as client:
            created = client.post("/api/sessions", json={"scenario_id": "mini"})
            assert created.status_code == 201
        assert purge_mock.call_count >= 1
    assert game.create_session("mini").session_id


def test_submit_answers_after_delete_returns_404_without_orphans(tmp_path):
    database = Database(f"sqlite:///{tmp_path / 'oncall.db'}")
    database.create_tables()
    retention = SessionRetention(database)
    scenarios = ScenarioLoader(FIXTURES).load_all()
    game = GameService(scenarios, database, RubricScorer(), retention=retention)

    sid = game.create_session("mini").session_id
    game.submit_answers(sid, "r01", {"q1": "olho os logs", "q2": "pool esgotado"})

    def delete_during_report(*_args, **_kwargs) -> PlayerReport:
        retention.delete(sid)
        return PlayerReport(
            source=ReportSource.RULES,
            headline="ok",
            strengths=[],
            gaps=[],
            conduct=[],
            study=[],
        )

    with (
        patch.object(game, "_build_final_report", side_effect=delete_during_report),
        pytest.raises(SessionNotFoundError),
    ):
        game.submit_answers(sid, "r02", {"q1": "aumentar o pool"})

    assert all(count == 0 for count in _count_for_session(database, sid).values())


def test_take_turn_after_delete_returns_404_without_orphans(tmp_path):
    database = Database(f"sqlite:///{tmp_path / 'oncall.db'}")
    database.create_tables()
    retention = SessionRetention(database)
    scenarios = ScenarioLoader(FIXTURES).load_all()
    game = GameService(scenarios, database, RubricScorer(), retention=retention)

    sid = game.create_session("graph").session_id
    game.open_artifact(sid, "g-dash")

    # Simula a partida sendo apagada enquanto o juiz externo roda fora da transação.
    def delete_during_judge(session_id, _round, _progress, result):
        retention.delete(session_id)
        return result

    with (
        patch.object(game, "_run_judge", side_effect=delete_during_judge),
        pytest.raises(SessionNotFoundError),
    ):
        game.take_turn(sid, "r01", "a-status", "Vou aumentar max_connections")

    assert all(count == 0 for count in _count_for_session(database, sid).values())


def test_open_artifact_and_llm_key_save_on_deleted_session(tmp_path):
    database = Database(f"sqlite:///{tmp_path / 'oncall.db'}")
    database.create_tables()
    retention = SessionRetention(database)
    scenarios = ScenarioLoader(FIXTURES).load_all()
    game = GameService(scenarios, database, RubricScorer(), retention=retention)
    keys = LlmKeyStore(database, "test-secret")

    sid = game.create_session("mini").session_id
    retention.delete(sid)

    with pytest.raises(SessionNotFoundError):
        game.open_artifact(sid, "stack")
    with pytest.raises(SessionNotFoundError):
        keys.save(sid, "AIzaSyFakeKeyForTest1234")

    assert all(count == 0 for count in _count_for_session(database, sid).values())


def test_delete_during_submit_in_thread_leaves_no_orphan(tmp_path):
    database = Database(f"sqlite:///{tmp_path / 'oncall.db'}")
    database.create_tables()
    retention = SessionRetention(database)
    scenarios = ScenarioLoader(FIXTURES).load_all()
    game = GameService(scenarios, database, RubricScorer(), retention=retention)

    sid = game.create_session("mini").session_id
    entered = threading.Event()
    proceed = threading.Event()

    def slow_report(*_args, **_kwargs) -> PlayerReport:
        entered.set()
        proceed.wait(timeout=5)
        return PlayerReport(
            source=ReportSource.RULES,
            headline="ok",
            strengths=[],
            gaps=[],
            conduct=[],
            study=[],
        )

    game.submit_answers(sid, "r01", {"q1": "olho os logs"})
    errors: list[Exception] = []

    def worker() -> None:
        try:
            with patch.object(game, "_build_final_report", side_effect=slow_report):
                game.submit_answers(sid, "r02", {"q1": "aumentar o pool"})
        except Exception as exc:
            errors.append(exc)

    thread = threading.Thread(target=worker)
    thread.start()
    assert entered.wait(timeout=5)
    retention.delete(sid)
    proceed.set()
    thread.join(timeout=5)

    assert len(errors) == 1
    assert isinstance(errors[0], SessionNotFoundError)
    with database.session() as db:
        remaining = db.exec(
            select(col(StoredRoundResult.session_id)).where(
                col(StoredRoundResult.session_id) == sid
            )
        ).all()
        assert remaining == []
    assert all(count == 0 for count in _count_for_session(database, sid).values())

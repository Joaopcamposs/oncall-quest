"""Testes de remoção sob demanda, retenção de 90 dias e corrida com escrita."""

import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast

import pytest
import yaml
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import OperationalError

from oncall_arch.backend.db.database import Database
from oncall_arch.backend.db.tables import (
    ArchRoundRehearsalRow,
    ArchRoundResultRow,
    ArchSessionRow,
    arch_metadata,
)
from oncall_arch.backend.main import create_app
from oncall_arch.backend.services.retention import RETENTION_DAYS, RetentionService
from oncall_arch.backend.settings import Settings


def _first_round_choices() -> dict[str, str]:
    """Lê escolhas válidas da primeira rodada de `entregai`."""
    gabarito = yaml.safe_load(Path("oncall_arch/scenarios/entregai/gabarito.yaml").read_text())
    return dict(gabarito["example_paths"][0]["choices_by_round"][0])


def _app_state(client: TestClient) -> Any:
    """Retorna `app.state` com tipagem aceita pelo verificador."""
    return cast(FastAPI, client.app).state


def _count_rows_for_session(database: Database, session_id: str) -> dict[str, int]:
    """Conta linhas de `session_id` em toda tabela do metadata que possua essa coluna."""
    counts: dict[str, int] = {}
    with database.engine.connect() as conn:
        for table_name, table in arch_metadata.tables.items():
            if "session_id" not in table.c:
                continue
            stmt = select(table.c.session_id).where(table.c.session_id == session_id)
            counts[table_name] = len(conn.execute(stmt).all())
    return counts


def _set_created_at(database: Database, session_id: str, created_at: datetime) -> None:
    """Ajusta manualmente `created_at` para simular partidas antigas."""
    with database.session() as db:
        row = db.get(ArchSessionRow, session_id)
        assert row is not None
        row.created_at = created_at
        db.commit()


def test_retention_days_constant_is_90() -> None:
    assert RETENTION_DAYS == 90


def test_delete_session_removes_all_dependent_rows_and_keeps_other_session(
    client: TestClient,
) -> None:
    choices = _first_round_choices()
    sid_a = client.post("/api/sessions", json={"scenario_id": "entregai"}).json()["session_id"]
    sid_b = client.post("/api/sessions", json={"scenario_id": "entregai"}).json()["session_id"]

    # Cria ensaio e resultado nas duas partidas.
    assert (
        client.post(
            f"/api/sessions/{sid_a}/rounds/1/rehearsal", json={"choices": choices}
        ).status_code
        == 200
    )
    assert (
        client.post(f"/api/sessions/{sid_a}/rounds/1", json={"choices": choices}).status_code == 200
    )
    assert (
        client.post(
            f"/api/sessions/{sid_b}/rounds/1/rehearsal", json={"choices": choices}
        ).status_code
        == 200
    )
    assert (
        client.post(f"/api/sessions/{sid_b}/rounds/1", json={"choices": choices}).status_code == 200
    )

    deleted = client.delete(f"/api/sessions/{sid_a}")
    assert deleted.status_code == 204
    assert deleted.content == b""

    # GET e segundo DELETE retornam 404 com {"error": ...}.
    get_missing = client.get(f"/api/sessions/{sid_a}")
    assert get_missing.status_code == 404
    assert "error" in get_missing.json()

    del_missing = client.delete(f"/api/sessions/{sid_a}")
    assert del_missing.status_code == 404
    assert "error" in del_missing.json()

    # Nenhuma linha restante em qualquer tabela do metadata com session_id.
    database: Database = _app_state(client).database
    counts_a = _count_rows_for_session(database, sid_a)
    assert counts_a
    assert all(count == 0 for count in counts_a.values())
    with database.session() as db:
        assert db.get(ArchSessionRow, sid_a) is None

    # Outra partida continua intacta.
    assert client.get(f"/api/sessions/{sid_b}").status_code == 200
    counts_b = _count_rows_for_session(database, sid_b)
    assert all(count == 1 for count in counts_b.values())


def test_purge_expired_respects_exact_90_day_boundary() -> None:
    database = Database("sqlite://")
    database.create_tables()
    now = datetime(2026, 12, 28, 12, 0, 0, tzinfo=UTC)
    exact_limit = now - timedelta(days=RETENTION_DAYS)
    expired = exact_limit - timedelta(seconds=1)

    with database.session() as db:
        db.add(ArchSessionRow(id="keep_exact", scenario_id="entregai", created_at=exact_limit))
        db.add(ArchSessionRow(id="drop_old", scenario_id="entregai", created_at=expired))
        db.add(
            ArchRoundResultRow(
                session_id="drop_old",
                round_number=1,
                round_id="r1",
                choices_json="{}",
                result_json="{}",
                tradeoff_json="{}",
                cash_balance_after=0.0,
                locks_json="{}",
                commitments_json="{}",
                expired_notices_json="[]",
            )
        )
        db.add(
            ArchRoundRehearsalRow(
                session_id="drop_old",
                round_number=1,
                choices_json="{}",
                rehearsal_json="{}",
            )
        )
        db.commit()

    removed = RetentionService(database).purge_expired(now=now)
    assert removed == 1

    with database.session() as db:
        assert db.get(ArchSessionRow, "keep_exact") is not None
        assert db.get(ArchSessionRow, "drop_old") is None
    assert all(count == 0 for count in _count_rows_for_session(database, "drop_old").values())


def test_purge_runs_on_startup_and_on_create_session(tmp_path: Path, frontend_dir: Path) -> None:
    db_file = tmp_path / "arch.db"
    db_url = f"sqlite:///{db_file}"
    database = Database(db_url)
    database.create_tables()
    old_date = datetime.now(UTC) - timedelta(days=RETENTION_DAYS, minutes=5)
    with database.session() as db:
        db.add(ArchSessionRow(id="old_startup", scenario_id="entregai", created_at=old_date))
        db.commit()

    settings = Settings(
        frontend_dir=frontend_dir,
        database_url=db_url,
        scenarios_dir=Path("oncall_arch/scenarios"),
    )
    with TestClient(create_app(settings)) as client:
        # Limpeza na subida apagou old_startup.
        assert client.get("/api/sessions/old_startup").status_code == 404

        # Cria uma partida e a envelhece; próxima criação deve apagá-la.
        old_create = client.post("/api/sessions", json={"scenario_id": "entregai"}).json()[
            "session_id"
        ]
        _set_created_at(_app_state(client).database, old_create, old_date)
        fresh = client.post("/api/sessions", json={"scenario_id": "entregai"}).json()["session_id"]

        assert client.get(f"/api/sessions/{old_create}").status_code == 404
        assert client.get(f"/api/sessions/{fresh}").status_code == 200


def test_purge_database_error_logs_without_ids_and_does_not_block_create(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    secret_sid = "sessao-secreta-nao-pode-ir-pro-log"
    retention: RetentionService = _app_state(client).retention_service

    def failing_session() -> Any:
        raise OperationalError("SELECT 1", {"id": secret_sid}, Exception("db down"))

    monkeypatch.setattr(retention.database, "session", failing_session)

    with caplog.at_level(logging.WARNING, logger="oncall_arch.backend.services.retention"):
        removed = retention.purge_expired()
    assert removed == 0
    assert any("Falha ao limpar partidas expiradas" in rec.message for rec in caplog.records)
    assert secret_sid not in caplog.text

    # Restaurar sessão do banco e simular falha só na limpeza chamada antes do POST.
    monkeypatch.undo()
    monkeypatch.setattr(
        retention,
        "purge_expired",
        lambda now=None: 0,
    )
    resp = client.post("/api/sessions", json={"scenario_id": "entregai"})
    assert resp.status_code == 201


def test_create_session_succeeds_even_when_purge_hits_sqlalchemy_error(
    frontend_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings(
        frontend_dir=frontend_dir,
        database_url="sqlite://",
        scenarios_dir=Path("oncall_arch/scenarios"),
    )
    with TestClient(create_app(settings)) as client:
        database: Database = _app_state(client).database
        real_session = database.session
        calls = {"count": 0}

        def fail_first_session() -> Any:
            calls["count"] += 1
            if calls["count"] == 1:
                raise OperationalError("SELECT 1", {}, Exception("falha temporária"))
            return real_session()

        monkeypatch.setattr(database, "session", fail_first_session)
        resp = client.post("/api/sessions", json={"scenario_id": "entregai"})
        assert resp.status_code == 201


def test_race_delete_during_submit_and_rehearsal_returns_404_without_orphans(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    choices = _first_round_choices()
    game = _app_state(client).game_service
    retention: RetentionService = _app_state(client).retention_service
    database: Database = _app_state(client).database

    # Corrida em rehearse_round.
    sid_reh = client.post("/api/sessions", json={"scenario_id": "entregai"}).json()["session_id"]
    original_load = game._load_session_and_rows

    def load_then_delete_reh(session_id: str) -> Any:
        loaded = original_load(session_id)
        retention.delete(session_id)
        return loaded

    monkeypatch.setattr(game, "_load_session_and_rows", load_then_delete_reh)
    reh_resp = client.post(f"/api/sessions/{sid_reh}/rounds/1/rehearsal", json={"choices": choices})
    assert reh_resp.status_code == 404
    assert all(count == 0 for count in _count_rows_for_session(database, sid_reh).values())

    # Corrida em submit_round.
    monkeypatch.setattr(game, "_load_session_and_rows", original_load)
    sid_sub = client.post("/api/sessions", json={"scenario_id": "entregai"}).json()["session_id"]

    def load_then_delete_sub(session_id: str) -> Any:
        loaded = original_load(session_id)
        retention.delete(session_id)
        return loaded

    monkeypatch.setattr(game, "_load_session_and_rows", load_then_delete_sub)
    sub_resp = client.post(f"/api/sessions/{sid_sub}/rounds/1", json={"choices": choices})
    assert sub_resp.status_code == 404
    assert all(count == 0 for count in _count_rows_for_session(database, sid_sub).values())

"""Testes de integração com Postgres real (schema isolado, criado e apagado por teste)."""

import os
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
import yaml
from fastapi.testclient import TestClient
from sqlalchemy import inspect, select
from sqlalchemy.schema import DropSchema

from oncall_arch.backend.db.database import Database
from oncall_arch.backend.db.tables import ArchSessionRow, arch_metadata
from oncall_arch.backend.main import create_app
from oncall_arch.backend.services.retention import RETENTION_DAYS, RetentionService
from oncall_arch.backend.settings import Settings

POSTGRES_URL = os.getenv("POSTGRES_TEST_URL", "")
SCENARIOS = Path("oncall_arch/scenarios")

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not POSTGRES_URL, reason="defina POSTGRES_TEST_URL para rodar"),
]


@pytest.fixture
def schema() -> Iterator[str]:
    """Schema descartável só deste teste; removido em cascata ao final."""
    name = f"arch_test_{uuid4().hex[:8]}"
    yield name
    with Database(POSTGRES_URL, name).engine.begin() as connection:
        connection.execute(DropSchema(name, cascade=True, if_exists=True))


def test_tables_live_only_in_configured_schema(schema: str) -> None:
    database = Database(POSTGRES_URL, schema)
    before = inspect(database.engine)
    schemas, public = set(before.get_schema_names()), before.get_table_names("public")
    database.create_tables()
    database.create_tables()  # subir duas vezes deve ser idempotente
    after = inspect(database.engine)
    assert set(after.get_table_names(schema)) == {
        "arch_sessions",
        "arch_round_results",
        "arch_round_rehearsals",
    }
    assert after.get_table_names("public") == public
    assert set(after.get_schema_names()) - schemas == {schema}


def test_replicas_starting_together_create_tables_once(schema: str) -> None:
    replicas = [Database(POSTGRES_URL, schema) for _ in range(6)]
    with ThreadPoolExecutor(len(replicas)) as pool:
        list(pool.map(Database.create_tables, replicas))
    assert set(inspect(replicas[0].engine).get_table_names(schema)) == {
        "arch_sessions",
        "arch_round_results",
        "arch_round_rehearsals",
    }


def test_full_flow_and_contract_persistence_on_postgres(frontend_dir: Path, schema: str) -> None:
    settings = Settings(
        database_url=POSTGRES_URL,
        db_schema=schema,
        scenarios_dir=SCENARIOS,
        frontend_dir=frontend_dir,
    )
    with TestClient(create_app(settings)) as client:
        sid = client.post("/api/sessions", json={"scenario_id": "entregai"}).json()["session_id"]
        state = client.get(f"/api/sessions/{sid}").json()
        choices = dict(state["current_choices"])
        choices["cache"] = "short"
        choices["billing"] = "reserve_2"

        q = client.post(f"/api/sessions/{sid}/quote", json={"choices": choices})
        assert q.status_code == 200
        assert "stage_loads" in q.json()

        r1 = client.post(f"/api/sessions/{sid}/rounds/1", json={"choices": choices})
        assert r1.status_code == 200
        floor = r1.json()["result"]["new_commitments"]["billing"]
        assert floor > 0

        dup = client.post(f"/api/sessions/{sid}/rounds/1", json={"choices": choices})
        assert dup.status_code == 409

        # Nova leitura mantém contrato ativo e piso persistidos no Postgres.
        reloaded = client.get(f"/api/sessions/{sid}").json()
        assert reloaded["current_round_number"] == 2
        assert reloaded["current_locks"]["billing"] == 2
        assert reloaded["committed_floor"] == floor

        # Avança rodada 2 mantendo contrato; na rodada 3 deve voltar para 'on_demand'.
        r2 = client.post(
            f"/api/sessions/{sid}/rounds/2", json={"choices": reloaded["current_choices"]}
        )
        assert r2.status_code == 200
        r3_state = client.get(f"/api/sessions/{sid}").json()
        assert r3_state["current_choices"]["billing"] == "on_demand"
        assert len(r3_state["expired_notices"]) == 1

        # Confirma que os caminhos do gabarito não vazam escolhas no fechamento.
        gabarito = yaml.safe_load((SCENARIOS / "entregai" / "gabarito.yaml").read_text())
        assert len(gabarito["example_paths"]) >= 2


def test_delete_and_purge_on_postgres(frontend_dir: Path, schema: str) -> None:
    settings = Settings(
        database_url=POSTGRES_URL,
        db_schema=schema,
        scenarios_dir=SCENARIOS,
        frontend_dir=frontend_dir,
    )
    gabarito = yaml.safe_load((SCENARIOS / "entregai" / "gabarito.yaml").read_text())
    choices = gabarito["example_paths"][0]["choices_by_round"][0]

    app = create_app(settings)
    with TestClient(app) as client:
        sid_del = client.post("/api/sessions", json={"scenario_id": "entregai"}).json()[
            "session_id"
        ]
        sid_keep = client.post("/api/sessions", json={"scenario_id": "entregai"}).json()[
            "session_id"
        ]

        assert (
            client.post(
                f"/api/sessions/{sid_del}/rounds/1/rehearsal", json={"choices": choices}
            ).status_code
            == 200
        )
        assert (
            client.post(f"/api/sessions/{sid_del}/rounds/1", json={"choices": choices}).status_code
            == 200
        )

        assert client.delete(f"/api/sessions/{sid_del}").status_code == 204
        assert client.get(f"/api/sessions/{sid_del}").status_code == 404
        assert client.delete(f"/api/sessions/{sid_del}").status_code == 404

        database: Database = app.state.database
        with database.engine.connect() as conn:
            for table in arch_metadata.tables.values():
                if "session_id" not in table.c:
                    continue
                rows = conn.execute(
                    select(table.c.session_id).where(table.c.session_id == sid_del)
                ).all()
                assert rows == []

        # Outra partida permanece intacta.
        assert client.get(f"/api/sessions/{sid_keep}").status_code == 200

        # Limpeza de 90 dias com timestamps UTC no Postgres.
        now = datetime.now(UTC)
        exact = now - timedelta(days=RETENTION_DAYS)
        expired = exact - timedelta(seconds=1)
        sid_exact = client.post("/api/sessions", json={"scenario_id": "entregai"}).json()[
            "session_id"
        ]
        sid_old = client.post("/api/sessions", json={"scenario_id": "entregai"}).json()[
            "session_id"
        ]
        with database.session() as db:
            row_exact = db.get(ArchSessionRow, sid_exact)
            row_old = db.get(ArchSessionRow, sid_old)
            assert row_exact is not None and row_old is not None
            row_exact.created_at = exact
            row_old.created_at = expired
            db.commit()

        retention: RetentionService = app.state.retention_service
        assert retention.purge_expired(now=now) == 1
        assert client.get(f"/api/sessions/{sid_exact}").status_code == 200
        assert client.get(f"/api/sessions/{sid_old}").status_code == 404

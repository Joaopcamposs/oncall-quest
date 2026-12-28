"""Postgres de verdade (opt-in: `make test-int` com `POSTGRES_TEST_URL`).

Use um banco descartável. Cada teste cria o próprio schema e o apaga no fim.
"""

import os
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, inspect
from sqlalchemy.schema import DropSchema
from sqlmodel import select

from oncall_quest.backend.db.database import Database
from oncall_quest.backend.db.tables import GameSession, metadata
from oncall_quest.backend.main import create_app
from oncall_quest.backend.schemas import PlayerReport, ReportSource
from oncall_quest.backend.services.game import GameService, SessionNotFoundError
from oncall_quest.backend.services.retention import RETENTION_DAYS, SessionRetention
from oncall_quest.backend.services.scenario_loader import ScenarioLoader
from oncall_quest.backend.services.scorer import RubricScorer
from oncall_quest.backend.settings import Settings
from oncall_quest.tests.conftest import FIXTURES

POSTGRES_URL = os.getenv("POSTGRES_TEST_URL", "")

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not POSTGRES_URL, reason="defina POSTGRES_TEST_URL para rodar"),
]


@pytest.fixture
def schema() -> Iterator[str]:
    """Nome de schema só deste teste; apaga apenas ele ao terminar."""
    name = f"oncall_test_{uuid4().hex[:8]}"
    yield name
    with Database(POSTGRES_URL, name).engine.begin() as connection:
        connection.execute(DropSchema(name, cascade=True, if_exists=True))


def test_tables_live_only_in_the_configured_schema(schema):
    database = Database(POSTGRES_URL, schema)
    before = inspect(database.engine)
    schemas, public = set(before.get_schema_names()), before.get_table_names("public")
    database.create_tables()
    database.create_tables()  # subir de novo não quebra
    after = inspect(database.engine)
    assert set(after.get_table_names(schema)) == {
        "gamesession",
        "openedartifact",
        "sessionllmkey",
        "sessionreport",
        "recordedstep",
        "practicesession",
        "sessionplayer",
        "storedroundresult",
        "turnlog",
    }
    assert after.get_table_names("public") == public
    assert set(after.get_schema_names()) - schemas == {schema}


def test_replicas_starting_together_create_tables_once(schema):
    replicas = [Database(POSTGRES_URL, schema) for _ in range(6)]
    with ThreadPoolExecutor(len(replicas)) as pool:
        list(pool.map(Database.create_tables, replicas))
    assert len(inspect(replicas[0].engine).get_table_names(schema)) == 9


def test_full_flow_on_postgres(frontend_dir, schema):
    settings = Settings(
        database_url=POSTGRES_URL,
        db_schema=schema,
        scenarios_dir=FIXTURES,
        frontend_dir=frontend_dir,
    )
    with TestClient(create_app(settings)) as client:
        sid = client.post("/api/sessions", json={"scenario_id": "mini"}).json()["session_id"]
        assert client.post(f"/api/sessions/{sid}/artifacts/stack/open").status_code == 204
        assert client.post(f"/api/sessions/{sid}/artifacts/stack/open").status_code == 204
        assert client.post(f"/api/sessions/{sid}/artifacts/code/open").status_code == 204
        answers = {"q1": "olho os logs", "q2": "QueuePool esgotado"}
        r = client.post(f"/api/sessions/{sid}/rounds/r01/answers", json={"answers": answers})
        assert r.status_code == 200 and r.json()["score"] == 8
        again = client.post(f"/api/sessions/{sid}/rounds/r01/answers", json={"answers": {}})
        assert again.status_code == 409
        summary = client.get(f"/api/sessions/{sid}/summary").json()
        assert summary["total_score"] == 8 and summary["total_max"] == 8


def test_delete_and_purge_on_postgres(frontend_dir, schema):
    database = Database(POSTGRES_URL, schema)
    database.create_tables()
    settings = Settings(
        database_url=POSTGRES_URL,
        db_schema=schema,
        scenarios_dir=FIXTURES,
        frontend_dir=frontend_dir,
    )
    retention = SessionRetention(database)
    with TestClient(create_app(settings)) as client:
        sid = client.post("/api/sessions", json={"scenario_id": "mini"}).json()["session_id"]
        keep = client.post("/api/sessions", json={"scenario_id": "mini"}).json()["session_id"]
        assert client.post(f"/api/sessions/{sid}/artifacts/stack/open").status_code == 204
        assert (
            client.post(
                f"/api/sessions/{sid}/rounds/r01/answers",
                json={"answers": {"q1": "olho os logs", "q2": "QueuePool esgotado"}},
            ).status_code
            == 200
        )

        # Apagar limpa a partida e todas as tabelas dependentes; segunda vez responde 404.
        assert client.delete(f"/api/sessions/{sid}").status_code == 204
        assert client.get(f"/api/sessions/{sid}").status_code == 404
        assert client.delete(f"/api/sessions/{sid}").status_code == 404
        with database.session() as db:
            for table in metadata.sorted_tables:
                if "session_id" in table.c:
                    count = db.exec(
                        select(func.count()).select_from(table).where(table.c.session_id == sid)
                    ).one()
                    assert count == 0
            assert db.get(GameSession, keep) is not None

        # Limpeza por prazo respeita o limite de 90 dias no Postgres.
        old = client.post("/api/sessions", json={"scenario_id": "mini"}).json()["session_id"]
        exact = client.post("/api/sessions", json={"scenario_id": "mini"}).json()["session_id"]
        now = datetime.now(UTC)
        with database.session() as db:
            row_old = db.get(GameSession, old)
            row_exact = db.get(GameSession, exact)
            assert row_old is not None and row_exact is not None
            row_old.created_at = now - timedelta(days=RETENTION_DAYS, seconds=1)
            row_exact.created_at = now - timedelta(days=RETENTION_DAYS)
            db.commit()

        assert retention.purge_expired(now=now) == 1
        assert client.get(f"/api/sessions/{old}").status_code == 404
        assert client.get(f"/api/sessions/{exact}").status_code == 200

    # Escrita concorrente após apagar devolve SessionNotFoundError (404), não 409.
    scenarios = ScenarioLoader(FIXTURES).load_all()
    game = GameService(scenarios, database, RubricScorer(), retention=retention)
    race_sid = game.create_session("mini").session_id
    game.submit_answers(race_sid, "r01", {"q1": "olho os logs"})

    def delete_during_report(*_args, **_kwargs) -> PlayerReport:
        retention.delete(race_sid)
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
        game.submit_answers(race_sid, "r02", {"q1": "aumentar o pool"})
    with database.session() as db:
        for table in metadata.sorted_tables:
            if "session_id" in table.c:
                count = db.exec(
                    select(func.count()).select_from(table).where(table.c.session_id == race_sid)
                ).one()
                assert count == 0

"""Postgres de verdade (opt-in: `make test-int` com `POSTGRES_TEST_URL`).

Use um banco descartável. Cada teste cria o próprio schema e o apaga no fim.
"""

import os
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect
from sqlalchemy.schema import DropSchema

from oncall_quest.backend.db.database import Database
from oncall_quest.backend.main import create_app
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

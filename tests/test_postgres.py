"""Fluxo completo contra um Postgres de verdade (opt-in: `make test-int` com `POSTGRES_TEST_URL`).

Use um banco descartável: as partidas criadas pelo teste ficam lá.
"""

import os

import pytest
from fastapi.testclient import TestClient

from oncall.main import create_app
from oncall.settings import Settings
from tests.conftest import FIXTURES

POSTGRES_URL = os.getenv("POSTGRES_TEST_URL", "")

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not POSTGRES_URL, reason="defina POSTGRES_TEST_URL para rodar"),
]


def test_full_flow_on_postgres(tmp_path):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html></html>")
    settings = Settings(database_url=POSTGRES_URL, scenarios_dir=FIXTURES, frontend_dir=dist)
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

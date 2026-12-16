"""Chamadas simultâneas: a chave composta decide a corrida e a API nunca responde 500.

Usa SQLite em arquivo (`tmp_path`): o modo em memória divide uma conexão entre as threads e não
reproduz concorrência de verdade.
"""

import threading
from collections import Counter
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from oncall.main import create_app
from oncall.settings import Settings
from tests.conftest import FIXTURES

CALLS = 8
ROUNDS = 5


@pytest.fixture
def file_client(tmp_path) -> Iterator[TestClient]:
    """Cliente sobre SQLite em arquivo; erro do servidor vira resposta 500, não exceção."""
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html></html>")
    settings = Settings(
        database_url=f"sqlite:///{tmp_path / 'oncall.db'}",
        scenarios_dir=FIXTURES,
        frontend_dir=dist,
    )
    with TestClient(create_app(settings), raise_server_exceptions=False) as client:
        yield client


def race(client: TestClient, url: str, body: dict[str, dict[str, str]] | None) -> Counter[int]:
    """Dispara `CALLS` POSTs ao mesmo tempo (barreira) e conta os status HTTP."""
    barrier = threading.Barrier(CALLS)

    def synchronized(_: int) -> int:
        barrier.wait()
        return client.post(url, json=body).status_code

    with ThreadPoolExecutor(CALLS) as pool:
        return Counter(pool.map(synchronized, range(CALLS)))


def test_concurrent_open_of_same_artifact_is_idempotent(file_client):
    for _ in range(ROUNDS):
        sid = file_client.post("/api/sessions", json={"scenario_id": "mini"}).json()["session_id"]
        url = f"/api/sessions/{sid}/artifacts/stack/open"
        assert race(file_client, url, None) == {204: CALLS}
        # O ponto de evidência não se perde: abriu `stack` e `code`, então `e-open` acerta.
        assert file_client.post(f"/api/sessions/{sid}/artifacts/code/open").status_code == 204
        answers = {"answers": {"q2": "QueuePool esgotado"}}
        result = file_client.post(f"/api/sessions/{sid}/rounds/r01/answers", json=answers).json()
        assert {c["id"]: c["hit"] for c in result["criteria"]}["e-open"] is True


def test_concurrent_answers_to_same_round_yield_one_200_and_the_rest_409(file_client):
    for _ in range(ROUNDS):
        sid = file_client.post("/api/sessions", json={"scenario_id": "mini"}).json()["session_id"]
        url = f"/api/sessions/{sid}/rounds/r01/answers"
        body = {"answers": {"q1": "olho os logs"}}
        assert race(file_client, url, body) == {200: 1, 409: CALLS - 1}
        assert file_client.get(f"/api/sessions/{sid}").json()["completed_round_ids"] == ["r01"]

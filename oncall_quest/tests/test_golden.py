"""Runs golden_answers and golden_paths of every scenario in scenarios/ (plus fixtures)."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from oncall_quest.backend.domain.scenario import GoldenPath, Round, RoundMode, Scenario
from oncall_quest.backend.main import create_app
from oncall_quest.backend.services.scenario_loader import ScenarioLoader
from oncall_quest.backend.services.scorer import RubricScorer
from oncall_quest.backend.settings import Settings

ROOT = Path(__file__).resolve().parents[1]
SOURCES = [ROOT / "scenarios", Path(__file__).parent / "fixtures"]

CASES = [
    pytest.param(sc, rnd, g, id=f"{sc.id}-{sc.stack.id}-{rnd.id}-{g.label}")
    for src in SOURCES
    for stacks_map in ScenarioLoader(src).load_all().values()
    for sc in stacks_map.values()
    for rnd in sc.rounds
    for g in rnd.golden_answers
]

GRAPH_CASES = [
    pytest.param(src, sc, rnd, gp, id=f"{sc.id}-{sc.stack.id}-{rnd.id}-{gp.name or gp.label}")
    for src in SOURCES
    for stacks_map in ScenarioLoader(src).load_all().values()
    for sc in stacks_map.values()
    for rnd in sc.rounds
    for gp in rnd.golden_paths
]


@pytest.fixture(scope="module")
def clients(tmp_path_factory: pytest.TempPathFactory) -> Iterator[dict[Path, TestClient]]:
    """Uma aplicação por pasta de cenários: carregá-la a cada caso levava minutos.

    Cada caso abre a própria partida, então dividir a aplicação não mistura estado.
    """
    dist = tmp_path_factory.mktemp("dist")
    (dist / "assets").mkdir()
    (dist / "index.html").write_text("<html></html>")
    opened: dict[Path, TestClient] = {}
    for source in SOURCES:
        settings = Settings(database_url="sqlite://", scenarios_dir=source, frontend_dir=dist)
        opened[source] = TestClient(create_app(settings))
    yield opened
    for client in opened.values():
        client.close()


def _run_graph_path(client: TestClient, session_id: str, round_id: str, golden: GoldenPath) -> dict:
    """Executa um `golden_path` pela API e devolve o último payload `TurnState`."""
    last_body: dict = {}
    for turn in golden.turns:
        for artifact_id in turn.open:
            open_resp = client.post(f"/api/sessions/{session_id}/artifacts/{artifact_id}/open")
            assert open_resp.status_code == 204
        payload: dict[str, str] = {"action_id": turn.action}
        if turn.text is not None:
            payload["text"] = turn.text
        turn_resp = client.post(f"/api/sessions/{session_id}/rounds/{round_id}/turns", json=payload)
        assert turn_resp.status_code == 200
        last_body = turn_resp.json()
    while last_body.get("probe") is not None:
        probe_resp = client.post(
            f"/api/sessions/{session_id}/rounds/{round_id}/turns",
            json={"action_id": "probe", "text": "Ainda não tenho essa informação."},
        )
        assert probe_resp.status_code == 200
        last_body = probe_resp.json()
    return last_body


@pytest.mark.parametrize("scenario,rnd,golden", CASES)
def test_golden_answers(scenario, rnd, golden):
    result = RubricScorer().score(rnd, golden.answers, set(golden.opened_artifacts))
    hit = {c.id for c in result.criteria if c.hit}
    assert set(golden.expected_hits) <= hit, f"faltou acertar: {set(golden.expected_hits) - hit}"
    assert not (set(golden.expected_misses) & hit), (
        f"não deveria acertar: {set(golden.expected_misses) & hit}"
    )


@pytest.mark.parametrize("source_dir,scenario,rnd,golden", GRAPH_CASES)
def test_golden_paths(
    source_dir: Path,
    scenario: Scenario,
    rnd: Round,
    golden: GoldenPath,
    clients: dict[Path, TestClient],
):
    client = clients[source_dir]
    session = client.post(
        "/api/sessions", json={"scenario_id": scenario.id, "stack": scenario.stack.id}
    )
    assert session.status_code == 201
    sid = session.json()["session_id"]

    for prev in scenario.rounds:
        if prev.id == rnd.id:
            break
        if prev.mode == RoundMode.LINEAR:
            answers = prev.golden_answers[0].answers if prev.golden_answers else {}
            resp = client.post(
                f"/api/sessions/{sid}/rounds/{prev.id}/answers", json={"answers": answers}
            )
            assert resp.status_code == 200
        else:
            _run_graph_path(client, sid, prev.id, prev.golden_paths[0])

    state = _run_graph_path(client, sid, rnd.id, golden)
    result = state["result"]
    assert result is not None
    assert result["ending"] == golden.expected_ending
    hit = {c["id"] for c in result["criteria"] if c["hit"]}
    assert set(golden.expected_hits) <= hit, f"faltou acertar: {set(golden.expected_hits) - hit}"
    assert not (set(golden.expected_misses) & hit), (
        f"não deveria acertar: {set(golden.expected_misses) & hit}"
    )

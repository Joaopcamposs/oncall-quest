"""Fluxo da API do jogo pelo HTTP, sobre o cenário `mini` e um banco em memória."""

from fastapi.testclient import TestClient

from oncall_quest.backend.domain.scenario import Round
from oncall_quest.backend.main import create_app
from oncall_quest.backend.schemas import CriterionResult, Grade, RoundResult
from oncall_quest.backend.services.scorer import RubricScorer
from oncall_quest.backend.settings import Settings


def start(client: TestClient) -> str:
    """Abre uma partida no cenário `mini` e devolve o id."""
    r = client.post("/api/sessions", json={"scenario_id": "mini"})
    assert r.status_code == 201
    return r.json()["session_id"]


def test_health_and_docs(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/docs").status_code == 200


def test_cors_only_for_configured_origins(settings):
    preflight = {"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"}
    with TestClient(create_app(settings)) as client:
        r = client.options("/api/scenarios", headers=preflight)
        assert "access-control-allow-origin" not in r.headers
    allowed = Settings(
        database_url=settings.database_url,
        scenarios_dir=settings.scenarios_dir,
        frontend_dir=settings.frontend_dir,
        cors_origins=("http://localhost:5173",),
    )
    with TestClient(create_app(allowed)) as client:
        r = client.options("/api/scenarios", headers=preflight)
        assert r.headers["access-control-allow-origin"] == "http://localhost:5173"
        other = {"Origin": "http://evil.example", "Access-Control-Request-Method": "GET"}
        r = client.options("/api/scenarios", headers=other)
        assert "access-control-allow-origin" not in r.headers


def test_scenarios(client):
    lst = client.get("/api/scenarios").json()
    mini = next(s for s in lst if s["id"] == "mini")
    assert mini["rounds_count"] == 2
    d = client.get("/api/scenarios/mini").json()
    assert [r["id"] for r in d["rounds"]] == ["r01", "r02"]
    assert d["glossary"][0]["term"] == "Pod"
    assert client.get("/api/scenarios/zzz").status_code == 404


def test_unknown_session_and_scenario(client):
    assert client.post("/api/sessions", json={"scenario_id": "zzz"}).status_code == 404
    assert client.get("/api/sessions/nope").status_code == 404


def test_public_round_does_not_leak(client):
    sid = start(client)
    r = client.get(f"/api/sessions/{sid}/rounds/r01")
    assert r.status_code == 200
    raw = r.text
    for forbidden in ("rubric", "red_herring", "outcome", "Era o pool", "golden", "expected"):
        assert forbidden not in raw
    body = r.json()
    assert set(body["artifacts"][0]) == {"id", "type", "title", "language", "content"}
    assert set(body["questions"][0]) == {"id", "prompt", "max_chars"}


def test_future_round_forbidden_and_unknown_404(client):
    sid = start(client)
    assert client.get(f"/api/sessions/{sid}/rounds/r02").status_code == 403
    assert client.get(f"/api/sessions/{sid}/rounds/r99").status_code == 404
    assert client.post(f"/api/sessions/{sid}/artifacts/fix/open").status_code == 403
    assert client.post(f"/api/sessions/{sid}/artifacts/zzz/open").status_code == 404
    assert (
        client.post(f"/api/sessions/{sid}/rounds/r02/answers", json={"answers": {}}).status_code
        == 403
    )


def test_full_flow(client):
    sid = start(client)
    assert client.post(f"/api/sessions/{sid}/artifacts/stack/open").status_code == 204
    assert client.post(f"/api/sessions/{sid}/artifacts/stack/open").status_code == 204  # idempotent
    assert client.post(f"/api/sessions/{sid}/artifacts/code/open").status_code == 204

    r = client.post(
        f"/api/sessions/{sid}/rounds/r01/answers",
        json={"answers": {"q1": "olho os logs", "q2": "QueuePool esgotado"}},
    )
    assert r.status_code == 200
    res = r.json()
    assert res["score"] == 8 and res["max"] == 8 and res["grade"] == "S"
    assert res["next_round_id"] == "r02" and res["next_narrative"] == "Vem mais."
    assert res["explanation"] == "Era o pool."
    assert {c["id"]: c["hit"] for c in res["criteria"]}["e-open"] is True

    # one submission per round
    again = client.post(f"/api/sessions/{sid}/rounds/r01/answers", json={"answers": {}})
    assert again.status_code == 409

    st = client.get(f"/api/sessions/{sid}").json()
    assert st["current_round_id"] == "r02"
    assert st["completed_round_ids"] == ["r01"]
    assert st["total_score"] == 8 and st["total_max"] == 10

    # completed round stays readable; r02 now open
    assert client.get(f"/api/sessions/{sid}/rounds/r01").status_code == 200
    assert client.get(f"/api/sessions/{sid}/rounds/r02").status_code == 200

    r2 = client.post(
        f"/api/sessions/{sid}/rounds/r02/answers", json={"answers": {"q1": "aumentar o pool"}}
    )
    assert r2.json()["next_round_id"] is None
    st = client.get(f"/api/sessions/{sid}").json()
    assert st["current_round_id"] is None

    s = client.get(f"/api/sessions/{sid}/summary").json()
    assert [x["round_id"] for x in s["rounds"]] == ["r01", "r02"]
    assert s["total_score"] == 10 and s["total_max"] == 10 and s["grade"] == "S"


def test_evidence_not_given_without_open(client):
    sid = start(client)
    res = client.post(
        f"/api/sessions/{sid}/rounds/r01/answers", json={"answers": {"q2": "pool esgotado"}}
    ).json()
    assert {c["id"]: c["hit"] for c in res["criteria"]}["e-open"] is False


def test_validation_errors(client):
    sid = start(client)
    url = f"/api/sessions/{sid}/rounds/r01/answers"
    assert client.post(url, json={"answers": {"q9": "x"}}).status_code == 422
    assert client.post(url, json={"answers": {"q1": "x" * 201}}).status_code == 422
    assert client.post(url, json={}).status_code == 422


def test_sessions_are_isolated(client):
    a, b = start(client), start(client)
    client.post(f"/api/sessions/{a}/rounds/r01/answers", json={"answers": {}})
    assert client.get(f"/api/sessions/{b}").json()["completed_round_ids"] == []


def test_injected_scorer_is_used(settings):
    class FixedScorer(RubricScorer):
        def score(
            self, round: Round, answers: dict[str, str], opened_artifacts: set[str]
        ) -> RoundResult:
            return RoundResult(
                round_id=round.id,
                score=1,
                max=2,
                grade=Grade.C,
                criteria=[
                    CriterionResult(
                        id="x",
                        label="x",
                        kind=round.rubric[0].kind,
                        points=2,
                        earned=1,
                        hit=False,
                        feedback="fixo",
                    )
                ],
                explanation="juiz de teste",
            )

    with TestClient(create_app(settings, scorer=FixedScorer())) as client:
        sid = start(client)
        res = client.post(f"/api/sessions/{sid}/rounds/r01/answers", json={"answers": {}}).json()
        assert res["explanation"] == "juiz de teste" and res["next_round_id"] == "r02"

"""Contrato de erros: formato `{"error": ...}`, 422 sem eco do valor e 404 em JSON sob `/api`."""

from fastapi.testclient import TestClient

from oncall.domain.scenario import Round
from oncall.main import create_app
from oncall.schemas import RoundResult
from oncall.services.scorer import RubricScorer
from oncall.settings import Settings

HTML = {"Accept": "text/html"}


def start(client: TestClient) -> str:
    """Abre uma partida no cenário `mini`."""
    return client.post("/api/sessions", json={"scenario_id": "mini"}).json()["session_id"]


def test_domain_errors_use_error_format(client):
    sid = start(client)
    cases = [
        (client.get("/api/scenarios/zzz"), 404, "Cenário não encontrado."),
        (client.get("/api/sessions/nope"), 404, "Sessão não encontrada."),
        (client.get(f"/api/sessions/{sid}/rounds/r99"), 404, "Rodada não encontrada."),
        (client.post(f"/api/sessions/{sid}/artifacts/zzz/open"), 404, "Artefato não encontrado."),
        (client.get(f"/api/sessions/{sid}/rounds/r02"), 403, "Rodada ainda não liberada."),
    ]
    for response, status, message in cases:
        assert response.status_code == status
        assert response.json() == {"error": message}
    client.post(f"/api/sessions/{sid}/rounds/r01/answers", json={"answers": {}})
    again = client.post(f"/api/sessions/{sid}/rounds/r01/answers", json={"answers": {}})
    assert again.status_code == 409
    assert again.json() == {"error": "Rodada já respondida."}


def test_validation_error_lists_fields_without_echoing_values(client):
    secret = "valor-secreto-123"
    r = client.post("/api/sessions", json={"scenario_id": {"x": secret}})
    assert r.status_code == 422
    body = r.json()
    assert body["error"] == "Requisição inválida."
    assert body["details"][0]["field"] == "body.scenario_id"
    assert secret not in r.text


def test_answer_rules_are_422_with_details_and_no_echo(client):
    sid = start(client)
    url = f"/api/sessions/{sid}/rounds/r01/answers"
    unknown = client.post(url, json={"answers": {"q9": "x"}})
    assert unknown.status_code == 422
    assert unknown.json()["details"] == [
        {"field": "body.answers.q9", "message": "Pergunta desconhecida."}
    ]
    long_text = "segredo" * 100
    too_long = client.post(url, json={"answers": {"q1": long_text}})
    assert too_long.status_code == 422
    assert too_long.json()["details"][0]["field"] == "body.answers.q1"
    assert long_text not in too_long.text


def test_unknown_routes_are_json(client):
    r = client.get("/nope")
    assert r.status_code == 404 and r.json() == {"error": "Recurso não encontrado."}
    for method in ("get", "post", "delete"):
        r = getattr(client, method)("/api/nope")
        assert r.status_code == 404
        assert r.json() == {"error": "Recurso não encontrado."}


def test_unknown_api_route_stays_json_when_front_is_served_at_root(settings, tmp_path):
    (tmp_path / "index.html").write_text("<html><body>front</body></html>")
    app = create_app(
        Settings(
            database_url=settings.database_url,
            scenarios_dir=settings.scenarios_dir,
            frontend_dir=tmp_path,
        )
    )
    with TestClient(app) as client:
        # O front responde nas rotas dele, inclusive nas do React Router...
        assert "front" in client.get("/play", headers=HTML).text
        # ...mas `/api` nunca cai no index.html, mesmo para quem pede HTML.
        r = client.get("/api/nope", headers=HTML)
        assert r.status_code == 404
        assert r.headers["content-type"].startswith("application/json")
        assert r.json() == {"error": "Recurso não encontrado."}
        # As rotas reais da API continuam valendo.
        assert client.get("/api/scenarios", headers=HTML).json()[0]["id"] == "mini"
        assert client.get("/health", headers=HTML).json() == {"status": "ok"}


def test_unhandled_exception_returns_safe_500(settings):
    secret = "detalhe-interno-do-banco"

    class BrokenScorer(RubricScorer):
        def score(
            self, round: Round, answers: dict[str, str], opened_artifacts: set[str]
        ) -> RoundResult:
            raise RuntimeError(secret)

    app = create_app(settings, scorer=BrokenScorer())
    with TestClient(app, raise_server_exceptions=False) as client:
        sid = start(client)
        r = client.post(f"/api/sessions/{sid}/rounds/r01/answers", json={"answers": {}})
        assert r.status_code == 500
        assert r.json() == {"error": "Erro interno. Tente de novo."}
        assert secret not in r.text

"""Contrato HTTP básico do módulo."""


def test_unknown_api_route_is_json_404(client):
    missing = client.get("/api/nope", headers={"Accept": "text/html"})
    assert missing.status_code == 404
    assert missing.json() == {"error": "Recurso não encontrado."}

"""Contrato HTTP, isolamento entre partidas e proteção contra vazamento do gabarito."""

import json
import uuid


def test_session_id_is_uuid7(client):
    created = client.post("/api/sessions", json={"scenario_id": "customer-order-history"})
    assert created.status_code == 201
    sid = created.json()["session_id"]
    assert len(sid) == 32
    assert uuid.UUID(sid).version == 7


def test_unknown_api_route_is_json_404(client):
    missing = client.get("/api/nope", headers={"Accept": "text/html"})
    assert missing.status_code == 404
    assert missing.json() == {"error": "Recurso não encontrado."}


def test_scenarios_and_categories_do_not_leak_answer_key(client):
    scenarios_resp = client.get("/api/scenarios")
    assert scenarios_resp.status_code == 200
    scenarios = scenarios_resp.json()
    assert [item["difficulty"] for item in scenarios] == ["easy", "medium", "hard"]

    raw_scenarios = json.dumps(scenarios, ensure_ascii=False).lower()
    for forbidden in ("gabarito", "accepted_lines", "accepted_categories", "weight", "issues"):
        assert forbidden not in raw_scenarios

    cat_resp = client.get("/api/categories")
    assert cat_resp.status_code == 200
    cat_body = cat_resp.json()
    assert len(cat_body["categories"]) == 13
    assert cat_body["scoring_rules"]["max_comments"] == 20
    assert "gabarito" not in json.dumps(cat_body, ensure_ascii=False).lower()


def test_create_get_submit_and_reject_second_submission(client):
    created = client.post("/api/sessions", json={"scenario_id": "customer-order-history"})
    assert created.status_code == 201
    sid = created.json()["session_id"]

    opened = client.get(f"/api/sessions/{sid}")
    assert opened.status_code == 200
    session_body = opened.json()
    assert session_body["result"] is None
    assert session_body["submitted_at"] is None
    # Arquivos alterados vêm antes dos inalterados.
    statuses = [f["status"] for f in session_body["files"]]
    assert statuses[-1] == "unchanged"
    assert all(status != "unchanged" for status in statuses[:-1])
    serialized = json.dumps(session_body, ensure_ascii=False).lower()
    assert "gabarito" not in serialized
    assert "production_impact" not in serialized
    assert "accepted_lines" not in serialized

    # Pega uma linha válida no diff para enviar uma marcação.
    router_file = next(f for f in session_body["files"] if f["path"] == "router.py")
    target_line = next(
        line
        for hunk in router_file["hunks"]
        for line in hunk["lines"]
        if "list_items_for_order(session, order.id)" in line["content"]
    )
    payload = {
        "verdict": "request_changes",
        "comments": [
            {
                "file": "router.py",
                "side": "new",
                "line": target_line["new_line"],
                "category": "query_performance",
                "note": "N+1 na listagem.",
            }
        ],
    }
    first_submit = client.post(f"/api/sessions/{sid}/review", json=payload)
    assert first_submit.status_code == 200
    result = first_submit.json()
    assert result["score"] == 30
    assert result["grade"] == "C"
    assert len(result["issues"]) == 3
    assert result["comments"][0]["note"] == "N+1 na listagem."

    # Recarregar a partida devolve o resultado salvo.
    reloaded = client.get(f"/api/sessions/{sid}")
    assert reloaded.status_code == 200
    assert reloaded.json()["result"] == result
    assert reloaded.json()["submitted_at"] is not None

    # Segunda submissão na mesma partida é recusada com 409.
    second_submit = client.post(f"/api/sessions/{sid}/review", json=payload)
    assert second_submit.status_code == 409
    assert "error" in second_submit.json()


def test_sessions_are_isolated(client):
    sid_a = client.post("/api/sessions", json={"scenario_id": "customer-order-history"}).json()[
        "session_id"
    ]
    sid_b = client.post("/api/sessions", json={"scenario_id": "customer-order-history"}).json()[
        "session_id"
    ]
    assert sid_a != sid_b

    submit_a = client.post(
        f"/api/sessions/{sid_a}/review", json={"verdict": "approve", "comments": []}
    )
    assert submit_a.status_code == 200

    session_b = client.get(f"/api/sessions/{sid_b}").json()
    assert session_b["result"] is None


def test_error_responses_404_and_422_without_leaking_values(client):
    assert client.post("/api/sessions", json={"scenario_id": "nao-existe"}).status_code == 404
    assert client.get("/api/sessions/inexistente").status_code == 404

    sid = client.post("/api/sessions", json={"scenario_id": "customer-order-history"}).json()[
        "session_id"
    ]
    # Linha fora do diff: 422 sem dica e sem repetir o número enviado.
    outside = client.post(
        f"/api/sessions/{sid}/review",
        json={
            "verdict": "request_changes",
            "comments": [
                {
                    "file": "guides/orders-api.md",
                    "side": "new",
                    "line": 1,
                    "category": "business_logic",
                }
            ],
        },
    )
    assert outside.status_code == 422
    assert outside.json() == {"error": "Há uma marcação em linha fora do diff."}

    # Duas marcações na mesma linha: 422.
    detail = client.get(f"/api/sessions/{sid}").json()
    router_file = next(f for f in detail["files"] if f["path"] == "router.py")
    added = next(
        line for hunk in router_file["hunks"] for line in hunk["lines"] if line["kind"] == "added"
    )
    duplicate = client.post(
        f"/api/sessions/{sid}/review",
        json={
            "verdict": "request_changes",
            "comments": [
                {
                    "file": "router.py",
                    "side": "new",
                    "line": added["new_line"],
                    "category": "business_logic",
                },
                {
                    "file": "router.py",
                    "side": "new",
                    "line": added["new_line"],
                    "category": "query_performance",
                },
            ],
        },
    )
    assert duplicate.status_code == 422
    assert duplicate.json() == {"error": "Há mais de uma marcação na mesma linha."}

    # Categoria desconhecida: 422 sem ecoar o valor enviado.
    bad_cat = client.post(
        f"/api/sessions/{sid}/review",
        json={
            "verdict": "request_changes",
            "comments": [
                {
                    "file": "router.py",
                    "side": "new",
                    "line": added["new_line"],
                    "category": "segredo_que_nao_pode_ecoar",
                }
            ],
        },
    )
    assert bad_cat.status_code == 422
    assert "segredo_que_nao_pode_ecoar" not in bad_cat.text
    assert "details" in bad_cat.json()

    # Mais de 20 marcações: 422.
    too_many = [
        {
            "file": "router.py",
            "side": "new",
            "line": idx,
            "category": "business_logic",
        }
        for idx in range(1, 22)
    ]
    cap_resp = client.post(
        f"/api/sessions/{sid}/review",
        json={"verdict": "request_changes", "comments": too_many},
    )
    assert cap_resp.status_code == 422

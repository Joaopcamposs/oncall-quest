"""Fluxo HTTP da rodada em turnos (grafo): estado, ações, vazamento, limites e erros."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect, text

from oncall_quest.backend.db.database import Database
from oncall_quest.backend.db.tables import GameSession, TurnLog
from oncall_quest.backend.main import create_app


def start_graph(client: TestClient) -> str:
    """Abre uma partida no cenário `graph` e devolve o id da sessão."""
    r = client.post("/api/sessions", json={"scenario_id": "graph"})
    assert r.status_code == 201
    return r.json()["session_id"]


def collect_keys(payload: object) -> set[str]:
    """Extrai todas as chaves de objetos JSON aninhados."""
    if isinstance(payload, dict):
        keys = set(payload.keys())
        for value in payload.values():
            keys |= collect_keys(value)
        return keys
    if isinstance(payload, list):
        keys: set[str] = set()
        for item in payload:
            keys |= collect_keys(item)
        return keys
    return set()


def test_turn_initial_state(client: TestClient):
    sid = start_graph(client)
    rnd = client.get(f"/api/sessions/{sid}/rounds/r01")
    assert rnd.status_code == 200
    rnd_body = rnd.json()
    assert rnd_body["mode"] == "graph"
    assert rnd_body["questions"] == []
    assert [a["id"] for a in rnd_body["artifacts"]] == ["g-dash"]

    r = client.get(f"/api/sessions/{sid}/rounds/r01/turn")
    assert r.status_code == 200
    body = r.json()
    assert body["node_id"] == "n-start"
    assert body["clock"] == "21h07"
    assert body["timer"] is None
    assert body["result"] is None
    assert [a["id"] for a in body["artifacts"]] == ["g-dash"]
    assert [a["id"] for a in body["actions"]] == ["a-sentry", "a-logs", "a-wait", "a-status"]
    assert [entry["kind"] for entry in body["transcript"]] == ["message", "message"]
    assert body["transcript"][0]["from"] == "pagerduty"
    wait_action = next(a for a in body["actions"] if a["id"] == "a-wait")
    assert "timer_seconds" not in wait_action
    assert "timer_nudge" not in wait_action


def test_turn_state_never_leaks(client: TestClient):
    sid = start_graph(client)
    r = client.get(f"/api/sessions/{sid}/rounds/r01/turn")
    assert r.status_code == 200
    keys = collect_keys(r.json())
    assert keys.isdisjoint({"routes", "rubric", "red_herring", "ending", "goto"})
    for hidden_node in ("n-wait", "n-cobra", "n-call", "n-maxconn", "n-end-good"):
        assert hidden_node not in r.text
    for hidden_artifact in ("g-stack", "g-code", "g-noise"):
        assert hidden_artifact not in r.text


def test_reply_too_long_422(client: TestClient):
    sid = start_graph(client)
    secret = "segredo" * 40
    r = client.post(
        f"/api/sessions/{sid}/rounds/r01/turns",
        json={"action_id": "a-status", "text": secret},
    )
    assert r.status_code == 422
    assert r.json()["details"][0]["field"] == "body.text"
    assert secret not in r.text


def test_reply_without_text_422(client: TestClient):
    sid = start_graph(client)
    r = client.post(
        f"/api/sessions/{sid}/rounds/r01/turns",
        json={"action_id": "a-status"},
    )
    assert r.status_code == 422
    assert r.json()["details"][0]["field"] == "body.text"


def test_unknown_action_422(client: TestClient):
    sid = start_graph(client)
    r = client.post(
        f"/api/sessions/{sid}/rounds/r01/turns",
        json={"action_id": "a-nao-existe"},
    )
    assert r.status_code == 422
    assert r.json()["details"][0]["field"] == "body.action_id"


def test_action_not_available_422(client: TestClient):
    sid = start_graph(client)
    # a-revert exige g-code aberto; sem abrir g-code, não está disponível.
    r = client.post(
        f"/api/sessions/{sid}/rounds/r01/turns",
        json={"action_id": "a-revert"},
    )
    assert r.status_code == 422
    assert r.json()["details"][0]["field"] == "body.action_id"


def test_turn_state_survives_reload(client: TestClient):
    sid = start_graph(client)
    client.post(f"/api/sessions/{sid}/rounds/r01/turns", json={"action_id": "a-sentry"})
    client.post(f"/api/sessions/{sid}/rounds/r01/turns", json={"action_id": "a-wait"})
    first = client.get(f"/api/sessions/{sid}/rounds/r01/turn")
    second = client.get(f"/api/sessions/{sid}/rounds/r01/turn")
    assert first.status_code == 200 and second.status_code == 200
    assert first.json() == second.json()
    assert first.json()["node_id"] == "n-wait"
    assert [a["id"] for a in first.json()["artifacts"]] == ["g-dash", "g-stack", "g-code"]


def test_revisit_shows_revisit_messages_only(client: TestClient):
    sid = start_graph(client)
    client.post(f"/api/sessions/{sid}/rounds/r01/turns", json={"action_id": "a-wait"})
    revisit = client.post(
        f"/api/sessions/{sid}/rounds/r01/turns", json={"action_id": "a-back-wait"}
    ).json()
    assert revisit["node_id"] == "n-start"
    texts = [entry["text"] for entry in revisit["transcript"]]
    assert texts.count("5xx na API") == 1
    assert texts.count("O que está acontecendo?") == 1
    assert texts[-1] == "E aí, já descobriu?"
    assert revisit["transcript"][-2]["kind"] == "player"
    assert revisit["transcript"][-2]["text"] == "Vou checar os dados."


def test_turns_isolated_between_sessions(client: TestClient):
    a = start_graph(client)
    b = start_graph(client)
    client.post(f"/api/sessions/{a}/rounds/r01/turns", json={"action_id": "a-sentry"})
    client.post(f"/api/sessions/{a}/rounds/r01/turns", json={"action_id": "a-wait"})
    state_b = client.get(f"/api/sessions/{b}/rounds/r01/turn").json()
    assert state_b["node_id"] == "n-start"
    assert [a["id"] for a in state_b["artifacts"]] == ["g-dash"]


def test_open_unrevealed_artifact_404(client: TestClient):
    sid = start_graph(client)
    # g-dash já foi revelado no nó inicial; g-stack ainda não foi revelado.
    assert client.post(f"/api/sessions/{sid}/artifacts/g-dash/open").status_code == 204
    r = client.post(f"/api/sessions/{sid}/artifacts/g-stack/open")
    assert r.status_code == 404
    assert r.json() == {"error": "Artefato não encontrado."}

    client.post(f"/api/sessions/{sid}/rounds/r01/turns", json={"action_id": "a-sentry"})
    assert client.post(f"/api/sessions/{sid}/artifacts/g-stack/open").status_code == 204


def test_answers_on_graph_round_409(client: TestClient):
    sid = start_graph(client)
    r = client.post(f"/api/sessions/{sid}/rounds/r01/answers", json={"answers": {}})
    assert r.status_code == 409


def test_turn_on_linear_round_409(client: TestClient):
    sid = client.post("/api/sessions", json={"scenario_id": "mini"}).json()["session_id"]
    assert client.get(f"/api/sessions/{sid}/rounds/r01/turn").status_code == 409
    assert (
        client.post(
            f"/api/sessions/{sid}/rounds/r01/turns", json={"action_id": "a-sentry"}
        ).status_code
        == 409
    )


def test_turn_limit_422(client: TestClient):
    sid = start_graph(client)
    for _ in range(200):
        ok = client.post(f"/api/sessions/{sid}/rounds/r01/turns", json={"action_id": "a-sentry"})
        assert ok.status_code == 200
    over = client.post(f"/api/sessions/{sid}/rounds/r01/turns", json={"action_id": "a-sentry"})
    assert over.status_code == 422


def test_ending_returns_result_and_unlocks_next_round(client: TestClient):
    sid = start_graph(client)
    client.post(f"/api/sessions/{sid}/rounds/r01/turns", json={"action_id": "a-sentry"})
    client.post(f"/api/sessions/{sid}/artifacts/g-stack/open")
    client.post(
        f"/api/sessions/{sid}/rounds/r01/turns",
        json={"action_id": "a-status", "text": "O pool está esgotado."},
    )
    end_res = client.post(
        f"/api/sessions/{sid}/rounds/r01/turns",
        json={"action_id": "a-plan", "text": "Vamos reverter a feature."},
    )
    assert end_res.status_code == 200
    body = end_res.json()
    assert body["node_id"] == "n-end-good"
    assert body["actions"] == []
    assert body["result"] is not None
    assert body["result"]["ending"] == "good"
    assert body["result"]["next_round_id"] == "r02"
    assert body["result"]["score"] == 8

    session_state = client.get(f"/api/sessions/{sid}").json()
    assert session_state["completed_round_ids"] == ["r01"]
    assert session_state["current_round_id"] == "r02"


def test_turn_after_ending_409(client: TestClient):
    sid = start_graph(client)
    client.post(
        f"/api/sessions/{sid}/rounds/r01/turns",
        json={"action_id": "a-status", "text": "Vou aumentar max_connections"},
    )
    again = client.post(
        f"/api/sessions/{sid}/rounds/r01/turns",
        json={"action_id": "a-sentry"},
    )
    assert again.status_code == 409


def test_turn_log_with_unknown_node_returns_404(settings):
    app = create_app(settings)
    with TestClient(app) as client:
        sid = start_graph(client)
        with app.state.game._database.session() as db:
            db.add(
                TurnLog(
                    session_id=sid,
                    round_id="r01",
                    seq=0,
                    node_from="n-start",
                    action_id="a-wait",
                    text=None,
                    node_to="n-removido",
                )
            )
            db.commit()

        get_resp = client.get(f"/api/sessions/{sid}/rounds/r01/turn")
        assert get_resp.status_code == 404
        assert get_resp.json() == {"error": "Sessão não encontrada."}

        post_resp = client.post(
            f"/api/sessions/{sid}/rounds/r01/turns",
            json={"action_id": "a-sentry"},
        )
        assert post_resp.status_code == 404
        assert post_resp.json() == {"error": "Sessão não encontrada."}


def test_turn_timer_from_text(client: TestClient):
    sid = start_graph(client)
    resp = client.post(
        f"/api/sessions/{sid}/rounds/r01/turns",
        json={"action_id": "a-status", "text": "Segura 5min que estou checando"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["node_id"] == "n-wait"
    assert body["timer"] == {
        "seconds": 300,
        "nudge": "Passaram 2 minutos, alguma novidade?",
    }


def test_turn_timer_default_when_no_duration(client: TestClient):
    sid = start_graph(client)
    resp = client.post(
        f"/api/sessions/{sid}/rounds/r01/turns",
        json={"action_id": "a-status", "text": "Me dá um momento"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["node_id"] == "n-wait"
    assert body["timer"] == {
        "seconds": 120,
        "nudge": "Passaram 2 minutos, alguma novidade?",
    }


def test_get_turn_never_returns_timer(client: TestClient):
    sid = start_graph(client)
    post_resp = client.post(
        f"/api/sessions/{sid}/rounds/r01/turns",
        json={"action_id": "a-status", "text": "Segura 30 segundos"},
    )
    assert post_resp.status_code == 200
    assert post_resp.json()["timer"] is not None

    get_resp = client.get(f"/api/sessions/{sid}/rounds/r01/turn")
    assert get_resp.status_code == 200
    assert get_resp.json()["timer"] is None


def test_session_stack_default_and_overlay(client: TestClient):
    default_sid = start_graph(client)
    assert client.get(f"/api/sessions/{default_sid}").json()["stack"] == "python"

    java_resp = client.post("/api/sessions", json={"scenario_id": "graph", "stack": "java"})
    assert java_resp.status_code == 201
    java_sid = java_resp.json()["session_id"]
    assert client.get(f"/api/sessions/{java_sid}").json()["stack"] == "java"

    client.post(f"/api/sessions/{java_sid}/rounds/r01/turns", json={"action_id": "a-sentry"})
    rnd = client.get(f"/api/sessions/{java_sid}/rounds/r01").json()
    code_art = next(a for a in rnd["artifacts"] if a["id"] == "g-code")
    assert code_art["title"] == "HomeController.java"
    assert code_art["language"] == "java"
    assert code_art["content"] == "maximumPoolSize=40"


@pytest.mark.parametrize("bad_stack", ["rust", "", "   "])
def test_create_session_invalid_stack_422(client: TestClient, bad_stack: str):
    resp = client.post("/api/sessions", json={"scenario_id": "graph", "stack": bad_stack})
    assert resp.status_code == 422
    body = resp.json()
    assert body["details"][0]["field"] == "body.stack"
    if bad_stack.strip():
        assert bad_stack not in resp.text


def test_scenarios_list_and_detail_with_stack(client: TestClient):
    catalog = client.get("/api/scenarios").json()
    graph_item = next(s for s in catalog if s["id"] == "graph")
    assert graph_item["stacks"] == [
        {"id": "python", "label": "Python · FastAPI"},
        {"id": "java", "label": "Java · Spring Boot"},
    ]

    detail = client.get("/api/scenarios/graph?stack=java").json()
    assert detail["stacks"] == graph_item["stacks"]
    assert any(g["term"] == "HikariCP" for g in detail["glossary"])

    bad = client.get("/api/scenarios/graph?stack=xx")
    assert bad.status_code == 422
    assert "xx" not in bad.text


def test_java_turn_canonicalizes_for_routing_and_keeps_original_transcript(client: TestClient):
    sid = client.post("/api/sessions", json={"scenario_id": "graph", "stack": "java"}).json()[
        "session_id"
    ]
    client.post(f"/api/sessions/{sid}/rounds/r01/turns", json={"action_id": "a-sentry"})
    client.post(f"/api/sessions/{sid}/artifacts/g-stack/open")

    original = "O HikariPool esgotou com 560 conexões"
    turn = client.post(
        f"/api/sessions/{sid}/rounds/r01/turns",
        json={"action_id": "a-status", "text": original},
    )
    assert turn.status_code == 200
    body = turn.json()
    # Canonicalizou "hikaripool" -> "queuepool" / rota de pool, mas preservou o texto original.
    assert body["node_id"] == "n-call"
    player_entries = [e for e in body["transcript"] if e["kind"] == "player"]
    assert player_entries[-1]["text"] == original


def test_session_with_removed_stack_returns_404(settings):
    app = create_app(settings)
    with TestClient(app) as client:
        sid = start_graph(client)
        with app.state.game._database.session() as db:
            row = db.get(GameSession, sid)
            assert row is not None
            row.stack = "stack-removida"
            db.commit()

        resp = client.get(f"/api/sessions/{sid}")
        assert resp.status_code == 404
        assert resp.json() == {"error": "Sessão não encontrada."}


def test_adds_stack_column_to_old_table(tmp_path: Path):
    db_path = tmp_path / "legacy.db"
    db = Database(f"sqlite:///{db_path}")
    with db.engine.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE gamesession ("
                "id VARCHAR NOT NULL PRIMARY KEY, "
                "scenario_id VARCHAR NOT NULL, "
                "created_at DATETIME NOT NULL)"
            )
        )
        conn.execute(
            text(
                "INSERT INTO gamesession (id, scenario_id, created_at) "
                "VALUES ('s1', 'graph', '2026-12-01 00:00:00')"
            )
        )

    db.create_tables()

    columns = {col["name"] for col in inspect(db.engine).get_columns("gamesession")}
    assert "stack" in columns
    with db.session() as session:
        row = session.get(GameSession, "s1")
        assert row is not None
        assert row.stack == "python"


def _reach_good_ending_without_probes_hit(client: TestClient, sid: str) -> dict:
    """Leva a partida ao fim bom de `graph` sem acertar `c-pool` nem `c-action`."""
    client.post(f"/api/sessions/{sid}/rounds/r01/turns", json={"action_id": "a-sentry"})
    client.post(f"/api/sessions/{sid}/artifacts/g-code/open")
    resp = client.post(f"/api/sessions/{sid}/rounds/r01/turns", json={"action_id": "a-revert"})
    assert resp.status_code == 200
    return resp.json()


def test_probe_asked_before_good_ending(client: TestClient):
    sid = start_graph(client)
    state = _reach_good_ending_without_probes_hit(client, sid)
    assert state["node_id"] == "n-end-good"
    assert state["probe"] == {
        "criterion_id": "c-pool",
        "question": "O que está acontecendo com as conexões?",
    }
    assert state["actions"] == []
    assert state["result"] is None
    assert state["transcript"][-1]["kind"] == "message"
    assert state["transcript"][-1]["from"] == "rafael"
    assert state["transcript"][-1]["text"] == "O que está acontecendo com as conexões?"
    texts = [entry["text"] for entry in state["transcript"]]
    assert "Perfeito, seguimos com o plano." not in texts


def test_probe_answer_scores_and_ends(client: TestClient):
    sid = start_graph(client)
    _reach_good_ending_without_probes_hit(client, sid)

    first = client.post(
        f"/api/sessions/{sid}/rounds/r01/turns",
        json={"action_id": "probe", "text": "O pool está esgotado."},
    )
    assert first.status_code == 200
    first_body = first.json()
    assert first_body["result"] is None
    assert first_body["actions"] == []
    assert first_body["probe"] == {
        "criterion_id": "c-action",
        "question": "Qual ação você propõe para resolver?",
    }
    assert first_body["transcript"][-2]["kind"] == "player"
    assert first_body["transcript"][-2]["text"] == "O pool está esgotado."
    assert first_body["transcript"][-1]["text"] == "Qual ação você propõe para resolver?"
    assert "Perfeito, seguimos com o plano." not in [e["text"] for e in first_body["transcript"]]

    second = client.post(
        f"/api/sessions/{sid}/rounds/r01/turns",
        json={"action_id": "probe", "text": "Nada mais a acrescentar."},
    )
    assert second.status_code == 200
    second_body = second.json()
    assert second_body["probe"] is None
    assert second_body["actions"] == []
    result = second_body["result"]
    assert result is not None
    assert result["ending"] == "good"
    by_id = {c["id"]: c for c in result["criteria"]}
    assert by_id["c-pool"]["hit"] is True
    assert by_id["c-action"]["hit"] is False
    assert second_body["transcript"][-2]["kind"] == "player"
    assert second_body["transcript"][-2]["text"] == "Nada mais a acrescentar."
    assert second_body["transcript"][-1]["kind"] == "message"
    assert second_body["transcript"][-1]["text"] == "Perfeito, seguimos com o plano."


def test_no_probe_when_all_hit_or_bad_ending(client: TestClient):
    sid_good = start_graph(client)
    client.post(f"/api/sessions/{sid_good}/rounds/r01/turns", json={"action_id": "a-sentry"})
    client.post(f"/api/sessions/{sid_good}/artifacts/g-stack/open")
    client.post(
        f"/api/sessions/{sid_good}/rounds/r01/turns",
        json={"action_id": "a-status", "text": "O pool está esgotado."},
    )
    good_end = client.post(
        f"/api/sessions/{sid_good}/rounds/r01/turns",
        json={"action_id": "a-plan", "text": "Vamos reverter a feature."},
    )
    assert good_end.status_code == 200
    assert good_end.json()["probe"] is None
    assert good_end.json()["result"] is not None
    assert good_end.json()["result"]["ending"] == "good"

    sid_bad = start_graph(client)
    bad_end = client.post(
        f"/api/sessions/{sid_bad}/rounds/r01/turns",
        json={"action_id": "a-status", "text": "Vou aumentar max_connections"},
    )
    assert bad_end.status_code == 200
    assert bad_end.json()["probe"] is None
    assert bad_end.json()["result"] is not None
    assert bad_end.json()["result"]["ending"] == "bad"


def test_probe_action_validation(client: TestClient):
    sid = start_graph(client)
    no_probe = client.post(
        f"/api/sessions/{sid}/rounds/r01/turns",
        json={"action_id": "probe", "text": "Tentando responder sem pergunta."},
    )
    assert no_probe.status_code == 422
    assert no_probe.json()["details"][0]["field"] == "body.action_id"

    _reach_good_ending_without_probes_hit(client, sid)

    normal_action = client.post(
        f"/api/sessions/{sid}/rounds/r01/turns",
        json={"action_id": "a-sentry"},
    )
    assert normal_action.status_code == 422
    assert normal_action.json()["details"][0]["field"] == "body.action_id"

    missing_text = client.post(
        f"/api/sessions/{sid}/rounds/r01/turns",
        json={"action_id": "probe"},
    )
    assert missing_text.status_code == 422
    assert missing_text.json()["details"][0]["field"] == "body.text"

    blank_text = client.post(
        f"/api/sessions/{sid}/rounds/r01/turns",
        json={"action_id": "probe", "text": "   "},
    )
    assert blank_text.status_code == 422
    assert blank_text.json()["details"][0]["field"] == "body.text"

    secret = "x" * 801
    too_long = client.post(
        f"/api/sessions/{sid}/rounds/r01/turns",
        json={"action_id": "probe", "text": secret},
    )
    assert too_long.status_code == 422
    assert too_long.json()["details"][0]["field"] == "body.text"
    assert secret not in too_long.text


def test_probe_survives_reload(client: TestClient):
    sid = start_graph(client)
    _reach_good_ending_without_probes_hit(client, sid)

    first_get = client.get(f"/api/sessions/{sid}/rounds/r01/turn")
    second_get = client.get(f"/api/sessions/{sid}/rounds/r01/turn")
    assert first_get.status_code == 200 and second_get.status_code == 200
    assert first_get.json() == second_get.json()
    assert first_get.json()["probe"] == {
        "criterion_id": "c-pool",
        "question": "O que está acontecendo com as conexões?",
    }

    client.post(
        f"/api/sessions/{sid}/rounds/r01/turns",
        json={"action_id": "probe", "text": "Não sei"},
    )
    after_first = client.get(f"/api/sessions/{sid}/rounds/r01/turn")
    assert after_first.status_code == 200
    assert after_first.json()["probe"] == {
        "criterion_id": "c-action",
        "question": "Qual ação você propõe para resolver?",
    }
    assert after_first.json()["transcript"][-2]["text"] == "Não sei"
    assert after_first.json()["transcript"][-1]["text"] == "Qual ação você propõe para resolver?"


def _rewrite_log(client: TestClient, sid: str, seq: int, values: dict[str, str]) -> None:
    """Deixa um turno gravado como o de uma partida jogada num roteiro mais antigo."""
    with client.app.state.game._database.session() as db:  # ty: ignore[missing-attribute]
        log = db.get(TurnLog, (sid, "r01", seq))
        for field, value in values.items():
            setattr(log, field, value)
        db.add(log)
        db.commit()


def test_session_survives_action_removed_from_script(client: TestClient):
    """Regressão: publicar um roteiro sem uma ação já usada dava 404 e o jogador perdia tudo."""
    sid = start_graph(client)
    url = f"/api/sessions/{sid}/rounds/r01"
    client.post(f"{url}/turns", json={"action_id": "a-status", "text": "me dá 2 minutos"})
    _rewrite_log(client, sid, 0, {"action_id": "a-antiga"})

    state = client.get(f"{url}/turn")
    assert state.status_code == 200
    assert state.json()["node_id"] == "n-wait"
    assert [e["text"] for e in state.json()["transcript"][-2:]] == [
        "me dá 2 minutos",
        "Ok, estou aguardando.",
    ]
    assert client.get(f"/api/sessions/{sid}/recording").status_code == 200
    back = client.post(f"{url}/turns", json={"action_id": "a-back-wait"})
    assert back.status_code == 200
    assert back.json()["node_id"] == "n-start"


def test_session_waiting_on_removed_probe_can_finish(client: TestClient):
    """Regressão: a pergunta extra saiu do roteiro com a partida parada nela."""
    sid = start_graph(client)
    url = f"/api/sessions/{sid}/rounds/r01"
    _reach_good_ending_without_probes_hit(client, sid)
    _rewrite_log(client, sid, 1, {"probe_ids": '["e-open"]'})

    pending = client.get(f"{url}/turn")
    assert pending.status_code == 200
    question = pending.json()["probe"]["question"]
    assert question
    assert pending.json()["transcript"][-1]["text"] == question

    done = client.post(f"{url}/turns", json={"action_id": "probe", "text": "Não."})
    assert done.status_code == 200
    assert done.json()["result"]["ending"] == "good"
    recorded = client.get(f"/api/sessions/{sid}/recording").json()["rounds"][0]["steps"][-1]
    assert recorded["prompt"] == question

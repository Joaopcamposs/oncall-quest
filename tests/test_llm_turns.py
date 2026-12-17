"""Testes de turno com diretor LLM: prioridade da regex, improviso, fallback e concorrência."""

from collections.abc import Callable
from datetime import timedelta

from fastapi.testclient import TestClient
from pydantic import BaseModel
from sqlalchemy import inspect, text

from oncall.db.database import Database
from oncall.db.tables import GameSession, SessionLlmKey, TurnLog, utc_now
from oncall.main import create_app
from oncall.services.llm import (
    GeminiClient,
    LlmKeyInvalidError,
    LlmUnavailableError,
    RouteChoice,
    VoiceMessage,
    VoiceResponse,
)
from oncall.settings import Settings

VALID_KEY = "AIza-valida-teste"


class ScriptedGeminiClient(GeminiClient):
    """Cliente falso programável para exercitar turnos completos via API."""

    def __init__(
        self,
        handler: Callable[[str, str, type[BaseModel]], BaseModel] | None = None,
    ) -> None:
        """Inicializa sem rede e registra todas as chamadas feitas."""
        super().__init__(model="gemini-fake", timeout_seconds=1.0)
        self._handler = handler
        self.calls: list[tuple[str, str, type[BaseModel]]] = []

    def validate_key(self, api_key: str) -> None:
        """Aceita somente `VALID_KEY`."""
        if api_key != VALID_KEY:
            raise LlmKeyInvalidError("Chave do Gemini inválida.")

    def generate_json(
        self,
        api_key: str,
        system: str,
        prompt: str,
        schema: type[BaseModel],
        max_output_tokens: int,
    ) -> BaseModel:
        """Registra e delega para o handler configurado."""
        self.calls.append((system, prompt, schema))
        if self._handler is not None:
            return self._handler(system, prompt, schema)
        if schema is RouteChoice:
            return RouteChoice(choice="default")
        return VoiceResponse(messages=[VoiceMessage(sender="rafael", text="Fala reescrita.")])


def _llm_settings(
    base: Settings,
    secret: str | None = "segredo-de-teste",
    max_calls: int = 150,
    db_url: str | None = None,
) -> Settings:
    """Configuração de teste com `LLM_KEY_SECRET` e teto configurável."""
    return Settings(
        database_url=db_url or base.database_url,
        db_schema=base.db_schema,
        scenarios_dir=base.scenarios_dir,
        frontend_dir=base.frontend_dir,
        cors_origins=base.cors_origins,
        llm_key_secret=secret,
        llm_max_calls_per_session=max_calls,
    )


def _start_graph_with_key(client: TestClient, stack: str = "python") -> str:
    """Abre sessão no cenário `graph` e salva a chave válida."""
    r = client.post("/api/sessions", json={"scenario_id": "graph", "stack": stack})
    assert r.status_code == 201
    sid = r.json()["session_id"]
    saved = client.post(f"/api/sessions/{sid}/llm-key", json={"api_key": VALID_KEY})
    assert saved.status_code == 200
    return sid


def test_regex_wins_over_llm(settings: Settings) -> None:
    """Texto que casa regex vai direto pela rota da regex sem chamar o classificador."""
    gemini = ScriptedGeminiClient()
    app = create_app(_llm_settings(settings), gemini=gemini)
    with TestClient(app) as client:
        sid = _start_graph_with_key(client)
        r = client.post(
            f"/api/sessions/{sid}/rounds/r01/turns",
            json={"action_id": "a-status", "text": "Vou aumentar max_connections"},
        )
        assert r.status_code == 200
        body = r.json()
        assert body["node_id"] == "n-maxconn"
        assert body["llm_status"] == "ok"
        assert all(call[2] is not RouteChoice for call in gemini.calls)

        with app.state.game._database.session() as db:
            log = db.get(TurnLog, (sid, "r01", 0))
            assert log is not None
            assert log.decided_by == "regex"


def test_llm_route_when_regex_falls_to_default(settings: Settings) -> None:
    """Sem match de regex, classificador escolhe rota 0 e nó visitado conta na nota."""

    def handler(_system: str, _prompt: str, schema: type[BaseModel]) -> BaseModel:
        if schema is RouteChoice:
            return RouteChoice(choice="0")
        return VoiceResponse(messages=[VoiceMessage(sender="rafael", text="Fala do LLM.")])

    gemini = ScriptedGeminiClient(handler)
    app = create_app(_llm_settings(settings), gemini=gemini)
    with TestClient(app) as client:
        sid = _start_graph_with_key(client)
        r = client.post(
            f"/api/sessions/{sid}/rounds/r01/turns",
            json={"action_id": "a-status", "text": "acho melhor mexer nos limites do banco"},
        )
        assert r.status_code == 200
        body = r.json()
        assert body["node_id"] == "n-maxconn"
        assert body["llm_status"] == "ok"
        assert body["result"] is not None
        penalty = next(c for c in body["result"]["criteria"] if c["id"] == "p-maxconn")
        assert penalty["hit"] is True

        with app.state.game._database.session() as db:
            log = db.get(TurnLog, (sid, "r01", 0))
            assert log is not None
            assert log.decided_by == "llm"


def test_stay_keeps_node_and_limits_to_two(settings: Settings) -> None:
    """No máximo 2 `stay` seguidos por nó; o 3º segue a rota padrão."""

    def handler(_system: str, _prompt: str, schema: type[BaseModel]) -> BaseModel:
        if schema is RouteChoice:
            return RouteChoice(choice="stay")
        return VoiceResponse(
            messages=[VoiceMessage(sender="rafael", text="Boa pergunta, mas foca!")]
        )

    gemini = ScriptedGeminiClient(handler)
    app = create_app(_llm_settings(settings), gemini=gemini)
    with TestClient(app) as client:
        sid = _start_graph_with_key(client)

        for _ in range(2):
            r = client.post(
                f"/api/sessions/{sid}/rounds/r01/turns",
                json={"action_id": "a-status", "text": "quanto tempo falta pro café?"},
            )
            assert r.status_code == 200
            assert r.json()["node_id"] == "n-start"

        r3 = client.post(
            f"/api/sessions/{sid}/rounds/r01/turns",
            json={"action_id": "a-status", "text": "mais uma pergunta lateral"},
        )
        assert r3.status_code == 200
        assert r3.json()["node_id"] == "n-cobra"


def test_stay_is_not_revisit(settings: Settings) -> None:
    """Após `stay`, o transcript mostra a fala improvisada e não `revisit_messages`."""

    def handler(_system: str, _prompt: str, schema: type[BaseModel]) -> BaseModel:
        if schema is RouteChoice:
            return RouteChoice(choice="stay")
        return VoiceResponse(messages=[VoiceMessage(sender="rafael", text="Improviso do Rafael.")])

    gemini = ScriptedGeminiClient(handler)
    app = create_app(_llm_settings(settings), gemini=gemini)
    with TestClient(app) as client:
        sid = _start_graph_with_key(client)
        r = client.post(
            f"/api/sessions/{sid}/rounds/r01/turns",
            json={"action_id": "a-status", "text": "oi, tudo bem?"},
        )
        assert r.status_code == 200
        texts = [entry["text"] for entry in r.json()["transcript"]]
        assert "Improviso do Rafael." in texts
        assert "E aí, já descobriu?" not in texts


def test_transcript_replays_generated_messages(settings: Settings) -> None:
    """GET do turno depois mostra exatamente as falas salvas em `messages_json`."""

    def handler(_system: str, _prompt: str, schema: type[BaseModel]) -> BaseModel:
        if schema is RouteChoice:
            return RouteChoice(choice="default")
        return VoiceResponse(
            messages=[VoiceMessage(sender="rafael", text="Fala única gerada agora.")]
        )

    gemini = ScriptedGeminiClient(handler)
    app = create_app(_llm_settings(settings), gemini=gemini)
    with TestClient(app) as client:
        sid = _start_graph_with_key(client)
        post = client.post(
            f"/api/sessions/{sid}/rounds/r01/turns",
            json={"action_id": "a-status", "text": "não sei ainda"},
        )
        assert post.status_code == 200
        get = client.get(f"/api/sessions/{sid}/rounds/r01/turn")
        assert get.status_code == 200
        assert get.json()["transcript"] == post.json()["transcript"]
        assert any(
            entry["text"] == "Fala única gerada agora." for entry in get.json()["transcript"]
        )


def test_fallback_on_failure(settings: Settings) -> None:
    """Falha ou timeout do Gemini segue determinístico com `llm_status == 'fallback'`."""

    def handler(_system: str, _prompt: str, _schema: type[BaseModel]) -> BaseModel:
        raise LlmUnavailableError("timeout")

    gemini = ScriptedGeminiClient(handler)
    app = create_app(_llm_settings(settings), gemini=gemini)
    with TestClient(app) as client:
        sid = _start_graph_with_key(client)
        r = client.post(
            f"/api/sessions/{sid}/rounds/r01/turns",
            json={"action_id": "a-status", "text": "sem match"},
        )
        assert r.status_code == 200
        body = r.json()
        assert body["node_id"] == "n-cobra"
        assert body["llm_status"] == "fallback"
        assert body["transcript"][-1]["text"] == "Preciso que você abra as evidências primeiro."


def test_key_expired_mid_round(settings: Settings) -> None:
    """Chave expirada no meio da rodada devolve `key_expired` e segue determinístico."""
    gemini = ScriptedGeminiClient()
    app = create_app(_llm_settings(settings), gemini=gemini)
    with TestClient(app) as client:
        sid = _start_graph_with_key(client)
        with app.state.game._database.session() as db:
            row = db.get(SessionLlmKey, sid)
            assert row is not None
            row.expires_at = utc_now() - timedelta(seconds=10)
            db.commit()

        r = client.post(
            f"/api/sessions/{sid}/rounds/r01/turns",
            json={"action_id": "a-status", "text": "sem match"},
        )
        assert r.status_code == 200
        body = r.json()
        assert body["node_id"] == "n-cobra"
        assert body["llm_status"] == "key_expired"
        assert gemini.calls == []


def test_invalid_key_is_forgotten(settings: Settings) -> None:
    """Chave revogada pelo provedor é apagada e devolve `llm_status == 'key_invalid'`."""

    def handler(_system: str, _prompt: str, _schema: type[BaseModel]) -> BaseModel:
        raise LlmKeyInvalidError("revogada")

    gemini = ScriptedGeminiClient(handler)
    app = create_app(_llm_settings(settings), gemini=gemini)
    with TestClient(app) as client:
        sid = _start_graph_with_key(client)
        r = client.post(
            f"/api/sessions/{sid}/rounds/r01/turns",
            json={"action_id": "a-status", "text": "sem match"},
        )
        assert r.status_code == 200
        assert r.json()["llm_status"] == "key_invalid"
        status = client.get(f"/api/sessions/{sid}/llm-key")
        assert status.status_code == 200
        assert status.json()["enabled"] is False


def test_call_limit(settings: Settings) -> None:
    """Ao atingir `max_llm_calls`, novos turnos caem em fallback e `llm_calls` não passa do teto."""

    def handler(_system: str, _prompt: str, schema: type[BaseModel]) -> BaseModel:
        if schema is RouteChoice:
            return RouteChoice(choice="default")
        return VoiceResponse(messages=[VoiceMessage(sender="rafael", text="Ok.")])

    gemini = ScriptedGeminiClient(handler)
    app = create_app(_llm_settings(settings, max_calls=1), gemini=gemini)
    with TestClient(app) as client:
        sid = _start_graph_with_key(client)
        r1 = client.post(
            f"/api/sessions/{sid}/rounds/r01/turns",
            json={"action_id": "a-wait"},
        )
        assert r1.status_code == 200
        assert r1.json()["llm_status"] == "ok"

        r2 = client.post(
            f"/api/sessions/{sid}/rounds/r01/turns",
            json={"action_id": "a-back-wait"},
        )
        assert r2.status_code == 200
        assert r2.json()["llm_status"] == "fallback"

        with app.state.game._database.session() as db:
            session_row = db.get(GameSession, sid)
            assert session_row is not None
            assert session_row.llm_calls == 1


def test_duplicate_seq_is_409(settings: Settings, tmp_path) -> None:
    """Conflito de `seq` duplicado na gravação responde 409 e nunca 500."""
    db_file = tmp_path / "conflict.db"
    app = create_app(
        _llm_settings(settings, db_url=f"sqlite:///{db_file}"),
        gemini=ScriptedGeminiClient(),
    )

    def conflicting_choose(*_args: object, **_kwargs: object) -> str:
        with app.state.game._database.session() as db:
            db.add(
                TurnLog(
                    session_id=sid,
                    round_id="r01",
                    seq=0,
                    node_from="n-start",
                    action_id="a-wait",
                    node_to="n-wait",
                )
            )
            db.commit()
        return "default"

    app.state.game._director.choose_route = conflicting_choose  # type: ignore[method-assign]
    app.state.game._director.voice = lambda *_a, **_k: []  # type: ignore[method-assign]

    with TestClient(app) as client:
        sid = _start_graph_with_key(client)
        r = client.post(
            f"/api/sessions/{sid}/rounds/r01/turns",
            json={"action_id": "a-status", "text": "sem match"},
        )
        assert r.status_code == 409
        assert r.json() == {"error": "Turno já registrado; recarregue a rodada."}


def test_stack_overlay_reaches_voice(settings: Settings) -> None:
    """Sessão na stack `java` envia à voz as falas já mescladas do overlay."""
    captured_prompts: list[str] = []

    def handler(_system: str, prompt: str, schema: type[BaseModel]) -> BaseModel:
        if schema is RouteChoice:
            return RouteChoice(choice="default")
        captured_prompts.append(prompt)
        return VoiceResponse(messages=[VoiceMessage(sender="rafael", text="Voz com HikariPool.")])

    gemini = ScriptedGeminiClient(handler)
    app = create_app(_llm_settings(settings), gemini=gemini)
    with TestClient(app) as client:
        sid = _start_graph_with_key(client, stack="java")
        client.post(f"/api/sessions/{sid}/rounds/r01/turns", json={"action_id": "a-sentry"})
        client.post(f"/api/sessions/{sid}/artifacts/g-stack/open")
        r = client.post(
            f"/api/sessions/{sid}/rounds/r01/turns",
            json={"action_id": "a-status", "text": "O pool esgotou"},
        )
        assert r.status_code == 200
        assert r.json()["node_id"] == "n-call"
        assert any("HikariPool" in p for p in captured_prompts)
        assert any("21h07" in p or "5xx" in p or "API" in p for p in captured_prompts)
        assert all("rubric" not in p.lower() for p in captured_prompts)


def test_without_key_is_unchanged(settings: Settings) -> None:
    """Sem chave configurada, `llm_status == 'off'` e o fluxo determinístico não muda."""
    gemini = ScriptedGeminiClient()
    app = create_app(_llm_settings(settings), gemini=gemini)
    with TestClient(app) as client:
        r_sess = client.post("/api/sessions", json={"scenario_id": "graph"})
        assert r_sess.status_code == 201
        sid = r_sess.json()["session_id"]

        turn = client.get(f"/api/sessions/{sid}/rounds/r01/turn")
        assert turn.status_code == 200
        assert turn.json()["llm_status"] == "off"

        post = client.post(
            f"/api/sessions/{sid}/rounds/r01/turns",
            json={"action_id": "a-status", "text": "sem match"},
        )
        assert post.status_code == 200
        assert post.json()["llm_status"] == "off"
        assert post.json()["node_id"] == "n-cobra"
        assert gemini.calls == []


def test_idempotent_add_columns_on_existing_db(tmp_path) -> None:
    """Bancos sem as colunas novas ganham `llm_calls`, `messages_json` e `decided_by`."""
    db_file = tmp_path / "legacy.db"
    db = Database(f"sqlite:///{db_file}")
    with db.engine.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE gamesession (id TEXT PRIMARY KEY, scenario_id TEXT, "
                "stack TEXT NOT NULL DEFAULT 'python', created_at DATETIME)"
            )
        )
        conn.execute(
            text(
                "CREATE TABLE turnlog (session_id TEXT, round_id TEXT, seq INTEGER, "
                "node_from TEXT, action_id TEXT, text TEXT, node_to TEXT, created_at DATETIME, "
                "PRIMARY KEY (session_id, round_id, seq))"
            )
        )

    db.create_tables()
    db.create_tables()

    with db.engine.connect() as conn:
        insp = inspect(conn)
        gs_cols = {c["name"] for c in insp.get_columns("gamesession")}
        tl_cols = {c["name"] for c in insp.get_columns("turnlog")}
        assert "llm_calls" in gs_cols
        assert "messages_json" in tl_cols
        assert "decided_by" in tl_cols


def test_ending_skips_voice_and_last_round_forgets_key(settings: Settings) -> None:
    """Nó com `ending` nunca passa pela voz; fim da última rodada apaga a chave."""
    gemini = ScriptedGeminiClient()
    app = create_app(_llm_settings(settings), gemini=gemini)
    with TestClient(app) as client:
        sid = _start_graph_with_key(client)
        r1 = client.post(
            f"/api/sessions/{sid}/rounds/r01/turns",
            json={"action_id": "a-status", "text": "Vou aumentar max_connections"},
        )
        assert r1.status_code == 200
        assert r1.json()["result"] is not None
        assert gemini.calls == []
        assert client.get(f"/api/sessions/{sid}/llm-key").json()["enabled"] is True

        r2 = client.post(
            f"/api/sessions/{sid}/rounds/r02/turns",
            json={"action_id": "a-flag", "text": "Desligar a flag."},
        )
        assert r2.status_code == 200
        assert r2.json()["result"] is not None
        assert client.get(f"/api/sessions/{sid}/llm-key").json()["enabled"] is False


def test_self_loop_route_is_revisit_not_stay(settings: Settings, tmp_path) -> None:
    """Rota com `goto` para o próprio nó usa `revisit_messages` na voz e não conta como `stay`."""
    scenarios_dir = tmp_path / "scenarios"
    round_dir = scenarios_dir / "loop" / "rounds"
    round_dir.mkdir(parents=True)
    (scenarios_dir / "loop" / "scenario.yaml").write_text(
        "id: loop\n"
        "title: Loop\n"
        "summary: Teste de self-loop\n"
        "difficulty: facil\n"
        "estimated_minutes: 5\n"
        "characters:\n"
        "  - { id: rafael, name: Rafael, role: Tech Lead }\n",
        encoding="utf-8",
    )
    (round_dir / "r01.yaml").write_text(
        "id: r01\n"
        "order: 1\n"
        "title: Loop\n"
        'clock: "21h00"\n'
        "mode: graph\n"
        "narrative: Teste.\n"
        "start: n-start\n"
        "nodes:\n"
        "  - id: n-start\n"
        "    messages:\n"
        '      - { from: rafael, text: "O que houve?" }\n'
        "    revisit_messages:\n"
        '      - { from: rafael, text: "Fala de revisita canônica." }\n'
        "    actions:\n"
        "      - id: a-reply\n"
        "        kind: reply\n"
        '        label: "Responder"\n'
        "        to: rafael\n"
        '        prompt: "Diga algo"\n'
        "        routes:\n"
        '          - match: [["voltar"]]\n'
        "            goto: n-start\n"
        "          - goto: n-end\n"
        "  - id: n-end\n"
        "    ending: good\n"
        "    messages:\n"
        '      - { from: rafael, text: "Fim." }\n'
        "    outcome:\n"
        '      explanation: "Fim."\n'
        "rubric:\n"
        "  - id: c-end\n"
        "    action_id: a-reply\n"
        '    label: "Respondeu"\n'
        "    kind: concept\n"
        "    points: 1\n"
        '    match: [["finalizar"]]\n'
        "golden_paths:\n"
        "  - label: good\n"
        "    turns:\n"
        "      - action: a-reply\n"
        '        text: "finalizar"\n'
        "    expected_ending: good\n",
        encoding="utf-8",
    )

    choices = iter(["0", "stay", "stay", "stay"])
    voice_prompts: list[str] = []

    def handler(_system: str, prompt: str, schema: type[BaseModel]) -> BaseModel:
        if schema is RouteChoice:
            return RouteChoice(choice=next(choices))
        voice_prompts.append(prompt)
        if "Fala de revisita canônica." in prompt:
            return VoiceResponse(
                messages=[VoiceMessage(sender="rafael", text="Revisita pela voz.")]
            )
        return VoiceResponse(messages=[VoiceMessage(sender="rafael", text="Improviso normal.")])

    loop_settings = Settings(
        database_url="sqlite://",
        scenarios_dir=scenarios_dir,
        frontend_dir=settings.frontend_dir,
        llm_key_secret="segredo-de-teste",
    )
    app = create_app(loop_settings, gemini=ScriptedGeminiClient(handler))
    with TestClient(app) as client:
        r_sess = client.post("/api/sessions", json={"scenario_id": "loop"})
        assert r_sess.status_code == 201
        sid = r_sess.json()["session_id"]
        assert (
            client.post(f"/api/sessions/{sid}/llm-key", json={"api_key": VALID_KEY}).status_code
            == 200
        )

        # Turno 0: classificador escolhe rota 0 (goto: n-start) -> revisita pela voz, decided_by=llm
        r0 = client.post(
            f"/api/sessions/{sid}/rounds/r01/turns",
            json={"action_id": "a-reply", "text": "sem match"},
        )
        assert r0.status_code == 200
        assert r0.json()["node_id"] == "n-start"
        assert r0.json()["transcript"][-1]["text"] == "Revisita pela voz."
        assert any("Fala de revisita canônica." in p for p in voice_prompts)
        with app.state.game._database.session() as db:
            log0 = db.get(TurnLog, (sid, "r01", 0))
            assert log0 is not None
            assert log0.decided_by == "llm"

        # Turnos 1 e 2: 2 stays seguidos ainda são permitidos
        for seq in (1, 2):
            r_stay = client.post(
                f"/api/sessions/{sid}/rounds/r01/turns",
                json={"action_id": "a-reply", "text": "pergunta lateral"},
            )
            assert r_stay.status_code == 200
            assert r_stay.json()["node_id"] == "n-start"
            assert r_stay.json()["transcript"][-1]["text"] == "Improviso normal."
            with app.state.game._database.session() as db:
                log_stay = db.get(TurnLog, (sid, "r01", seq))
                assert log_stay is not None
                assert log_stay.decided_by == "stay"

        # Turno 3: 3º stay é bloqueado (allow_stay=False) -> vai para n-end
        r3 = client.post(
            f"/api/sessions/{sid}/rounds/r01/turns",
            json={"action_id": "a-reply", "text": "mais um stay"},
        )
        assert r3.status_code == 200
        assert r3.json()["node_id"] == "n-end"

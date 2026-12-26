"""Testes de turno com chave LLM salva: roteiro fixo, concorrência 409 e limpeza no fim."""

from fastapi.testclient import TestClient
from pydantic import BaseModel
from sqlalchemy import inspect, text

from oncall_quest.backend.db.database import Database
from oncall_quest.backend.db.tables import TurnLog
from oncall_quest.backend.main import create_app
from oncall_quest.backend.schemas import DecidedBy
from oncall_quest.backend.services.judge import JudgeResponse
from oncall_quest.backend.services.llm import GeminiClient, LlmKeyInvalidError
from oncall_quest.backend.settings import Settings

VALID_KEY = "AIza-valida-teste"


class RecordingGeminiClient(GeminiClient):
    """Cliente falso que registra qualquer tentativa de chamada."""

    def __init__(self) -> None:
        """Inicializa sem rede e com lista vazia de chamadas."""
        super().__init__(model="gemini-fake", timeout_seconds=1.0)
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
        temperature: float | None = None,
    ) -> BaseModel:
        """Registra a chamada e devolve lista vazia de vereditos para o juiz."""
        self.calls.append((system, prompt, schema))
        return JudgeResponse(verdicts=[])


def _llm_settings(base: Settings, db_url: str | None = None) -> Settings:
    """Configuração de teste com `LLM_KEY_SECRET`."""
    return Settings(
        database_url=db_url or base.database_url,
        db_schema=base.db_schema,
        scenarios_dir=base.scenarios_dir,
        frontend_dir=base.frontend_dir,
        cors_origins=base.cors_origins,
        llm_key_secret="segredo-de-teste",
    )


def _start_graph_with_key(client: TestClient) -> str:
    """Abre sessão no cenário `graph` e salva a chave válida."""
    r = client.post("/api/sessions", json={"scenario_id": "graph", "stack": "python"})
    assert r.status_code == 201
    sid = r.json()["session_id"]
    saved = client.post(f"/api/sessions/{sid}/llm-key", json={"api_key": VALID_KEY})
    assert saved.status_code == 200
    return sid


def test_turn_ignores_llm_key(settings: Settings) -> None:
    """Com chave salva, um turno decide pela regex e não chama o cliente Gemini."""
    gemini = RecordingGeminiClient()
    app = create_app(_llm_settings(settings), gemini=gemini)
    with TestClient(app) as client:
        sid = _start_graph_with_key(client)
        client.post(f"/api/sessions/{sid}/rounds/r01/turns", json={"action_id": "a-sentry"})
        client.post(f"/api/sessions/{sid}/artifacts/g-stack/open")
        r = client.post(
            f"/api/sessions/{sid}/rounds/r01/turns",
            json={"action_id": "a-status", "text": "O pool está esgotado."},
        )
        assert r.status_code == 200
        body = r.json()
        assert body["node_id"] == "n-call"
        assert "llm_status" not in body
        assert gemini.calls == []

        with app.state.game._database.session() as db:
            log = db.get(TurnLog, (sid, "r01", 1))
            assert log is not None
            assert log.decided_by == DecidedBy.REGEX


def test_duplicate_seq_is_409(settings: Settings, tmp_path) -> None:
    """Conflito de `seq` duplicado na gravação responde 409 e nunca 500."""
    db_file = tmp_path / "conflict.db"
    app = create_app(
        _llm_settings(settings, db_url=f"sqlite:///{db_file}"),
        gemini=RecordingGeminiClient(),
    )
    original_resolve = app.state.game._resolve_route

    def conflicting_resolve(
        round,
        scenario,
        progress,
        action,
        text,
        opened,
    ) -> tuple[str, DecidedBy]:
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
        return original_resolve(
            round=round,
            scenario=scenario,
            progress=progress,
            action=action,
            text=text,
            opened=opened,
        )

    app.state.game._resolve_route = conflicting_resolve  # type: ignore[method-assign]

    with TestClient(app) as client:
        sid = _start_graph_with_key(client)
        r = client.post(
            f"/api/sessions/{sid}/rounds/r01/turns",
            json={"action_id": "a-status", "text": "sem match"},
        )
        assert r.status_code == 409
        assert r.json() == {"error": "Turno já registrado; recarregue a rodada."}


def test_idempotent_add_columns_on_existing_db(tmp_path) -> None:
    """Bancos sem as colunas adicionadas ganham `stack` e `decided_by`."""
    db_file = tmp_path / "legacy.db"
    db = Database(f"sqlite:///{db_file}")
    with db.engine.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE gamesession "
                "(id TEXT PRIMARY KEY, scenario_id TEXT, created_at DATETIME)"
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
        assert "stack" in gs_cols
        assert "decided_by" in tl_cols


def test_last_round_forgets_key(settings: Settings) -> None:
    """Fim da última rodada apaga a chave salva da sessão."""
    gemini = RecordingGeminiClient()
    app = create_app(_llm_settings(settings), gemini=gemini)
    with TestClient(app) as client:
        sid = _start_graph_with_key(client)
        r1 = client.post(
            f"/api/sessions/{sid}/rounds/r01/turns",
            json={"action_id": "a-status", "text": "Vou aumentar max_connections"},
        )
        assert r1.status_code == 200
        assert r1.json()["result"] is not None
        assert len(gemini.calls) == 1
        assert client.get(f"/api/sessions/{sid}/llm-key").json()["enabled"] is True

        r2 = client.post(
            f"/api/sessions/{sid}/rounds/r02/turns",
            json={"action_id": "a-flag", "text": "Desligar a flag."},
        )
        assert r2.status_code == 200
        assert r2.json()["result"] is not None
        assert client.get(f"/api/sessions/{sid}/llm-key").json()["enabled"] is False
        summary = client.get(f"/api/sessions/{sid}/summary")
        assert summary.status_code == 200
        assert summary.json()["report"]["source"] == "rules"

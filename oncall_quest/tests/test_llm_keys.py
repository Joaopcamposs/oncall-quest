"""Testes da chave LLM do jogador (cifragem, prazo, mascaramento, rotas e sigilo)."""

import logging
import os

import pytest
from fastapi.testclient import TestClient
from google.genai import errors as genai_errors
from pydantic import BaseModel

from oncall_quest.backend.db.database import Database
from oncall_quest.backend.db.tables import GameSession, SessionLlmKey
from oncall_quest.backend.main import create_app
from oncall_quest.backend.services.llm import GeminiClient, LlmKeyInvalidError, LlmUnavailableError
from oncall_quest.backend.services.llm_keys import LlmKeyStore
from oncall_quest.backend.settings import Settings

VALID_KEY = "AIza-valida"
INVALID_KEY = "AIza-invalida-segredo"


class FakeGeminiClient(GeminiClient):
    """Cliente falso do Gemini: aceita apenas `VALID_KEY`, sem rede."""

    def __init__(self) -> None:
        """Inicializa o cliente falso sem contato com a rede."""
        super().__init__(model="gemini-fake", timeout_seconds=1.0)

    def validate_key(self, api_key: str) -> None:
        """Aceita somente a chave de teste válida."""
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
        """Não usado na Task 2."""
        raise NotImplementedError


def _llm_settings(base: Settings, secret: str | None = "segredo-de-teste") -> Settings:
    """Copia as settings de fixture ligando (ou desligando) `llm_key_secret`."""
    return Settings(
        database_url=base.database_url,
        db_schema=base.db_schema,
        scenarios_dir=base.scenarios_dir,
        frontend_dir=base.frontend_dir,
        cors_origins=base.cors_origins,
        llm_key_secret=secret,
    )


def _start(client: TestClient) -> str:
    """Abre uma partida no cenário `mini`."""
    response = client.post("/api/sessions", json={"scenario_id": "mini"})
    assert response.status_code == 201
    return response.json()["session_id"]


def test_save_returns_masked_status_never_key(settings):
    app = create_app(_llm_settings(settings), gemini=FakeGeminiClient())
    with TestClient(app) as client:
        assert client.get("/api/config").json() == {
            "llm_available": True,
            "default_judge": False,
        }
        sid = _start(client)

        saved = client.post(f"/api/sessions/{sid}/llm-key", json={"api_key": VALID_KEY})
        assert saved.status_code == 200
        body = saved.json()
        assert body["enabled"] is True
        assert body["masked"] == "AIza…ida"
        assert body["expires_at"] is not None
        assert VALID_KEY not in saved.text

        fetched = client.get(f"/api/sessions/{sid}/llm-key")
        assert fetched.status_code == 200
        assert fetched.json() == body
        assert VALID_KEY not in fetched.text


def test_invalid_key_is_422_without_echo(settings):
    app = create_app(_llm_settings(settings), gemini=FakeGeminiClient())
    with TestClient(app) as client:
        sid = _start(client)
        r = client.post(f"/api/sessions/{sid}/llm-key", json={"api_key": INVALID_KEY})
        assert r.status_code == 422
        body = r.json()
        assert body["error"] == "Requisição inválida."
        assert body["details"] == [
            {"field": "body.api_key", "message": "Chave do Gemini inválida."}
        ]
        assert INVALID_KEY not in r.text


def test_key_never_logged(settings, caplog):
    app = create_app(_llm_settings(settings), gemini=FakeGeminiClient())
    with caplog.at_level(logging.DEBUG):
        with TestClient(app) as client:
            sid = _start(client)
            client.post(f"/api/sessions/{sid}/llm-key", json={"api_key": VALID_KEY})
            client.get(f"/api/sessions/{sid}/llm-key")
            client.delete(f"/api/sessions/{sid}/llm-key")
            client.post(f"/api/sessions/{sid}/llm-key", json={"api_key": INVALID_KEY})
    assert VALID_KEY not in caplog.text
    assert INVALID_KEY not in caplog.text


def test_forget_deletes(settings):
    app = create_app(_llm_settings(settings), gemini=FakeGeminiClient())
    with TestClient(app) as client:
        sid = _start(client)
        client.post(f"/api/sessions/{sid}/llm-key", json={"api_key": VALID_KEY})
        deleted = client.delete(f"/api/sessions/{sid}/llm-key")
        assert deleted.status_code == 204
        status = client.get(f"/api/sessions/{sid}/llm-key")
        assert status.status_code == 200
        assert status.json() == {"enabled": False, "masked": None, "expires_at": None}


def test_expired_key_is_gone(settings):
    app = create_app(_llm_settings(settings), gemini=FakeGeminiClient())
    with TestClient(app) as client:
        sid = _start(client)
        database: Database = app.state.game._database
        expired_store = LlmKeyStore(database, "segredo-de-teste", ttl_seconds=0)
        expired_store.save(sid, VALID_KEY)

        assert expired_store.get_key(sid) is None
        status = client.get(f"/api/sessions/{sid}/llm-key")
        assert status.status_code == 200
        assert status.json() == {"enabled": False, "masked": None, "expires_at": None}


def test_ciphertext_is_not_plaintext(settings):
    app = create_app(_llm_settings(settings), gemini=FakeGeminiClient())
    with TestClient(app) as client:
        sid = _start(client)
        r = client.post(f"/api/sessions/{sid}/llm-key", json={"api_key": VALID_KEY})
        assert r.status_code == 200

        database: Database = app.state.game._database
        with database.session() as db:
            row = db.get(SessionLlmKey, sid)
            assert row is not None
            assert VALID_KEY not in row.ciphertext
            assert row.masked == "AIza…ida"
        assert app.state.llm_keys.get_key(sid) == VALID_KEY


def test_feature_off_without_secret(settings):
    app = create_app(_llm_settings(settings, secret=None))
    with TestClient(app) as client:
        assert client.get("/api/config").json() == {
            "llm_available": False,
            "default_judge": False,
        }
        assert app.state.llm_keys is None
        assert app.state.gemini is None
        sid = _start(client)

        for response in (
            client.post(f"/api/sessions/{sid}/llm-key", json={"api_key": VALID_KEY}),
            client.get(f"/api/sessions/{sid}/llm-key"),
            client.delete(f"/api/sessions/{sid}/llm-key"),
        ):
            assert response.status_code == 503
            assert response.json() == {"error": "LLM indisponível neste servidor."}


def test_unknown_session_returns_404(settings):
    app = create_app(_llm_settings(settings), gemini=FakeGeminiClient())
    with TestClient(app) as client:
        for response in (
            client.post("/api/sessions/nope/llm-key", json={"api_key": VALID_KEY}),
            client.get("/api/sessions/nope/llm-key"),
            client.delete("/api/sessions/nope/llm-key"),
        ):
            assert response.status_code == 404
            assert response.json() == {"error": "Sessão não encontrada."}


def test_store_requires_existing_session():
    database = Database("sqlite://")
    database.create_tables()
    with database.session() as db:
        db.add(GameSession(id="s1", scenario_id="mini"))
        db.commit()
    store = LlmKeyStore(database, "segredo", ttl_seconds=60)
    status = store.save("s1", VALID_KEY)
    assert status.enabled is True
    assert store.get_key("s1") == VALID_KEY


def test_secret_rotation_drops_unreadable_key():
    database = Database("sqlite://")
    database.create_tables()
    with database.session() as db:
        db.add(GameSession(id="s1", scenario_id="mini"))
        db.commit()

    old_store = LlmKeyStore(database, "segredo-antigo", ttl_seconds=60)
    old_store.save("s1", VALID_KEY)

    new_store = LlmKeyStore(database, "segredo-novo", ttl_seconds=60)
    assert new_store.status("s1").enabled is False
    with database.session() as db:
        assert db.get(SessionLlmKey, "s1") is None

    old_store.save("s1", VALID_KEY)
    assert new_store.get_key("s1") is None
    with database.session() as db:
        assert db.get(SessionLlmKey, "s1") is None


def test_key_over_200_chars_is_422_without_echo(settings):
    app = create_app(_llm_settings(settings), gemini=FakeGeminiClient())
    with TestClient(app) as client:
        sid = _start(client)
        too_long = "AIza" + ("x" * 197)
        assert len(too_long) == 201
        r = client.post(f"/api/sessions/{sid}/llm-key", json={"api_key": too_long})
        assert r.status_code == 422
        assert r.json()["details"][0]["field"] == "body.api_key"
        assert too_long not in r.text


@pytest.mark.parametrize(
    ("code", "payload", "expected"),
    [
        (401, {"error": {"code": 401, "message": "Unauthorized"}}, LlmKeyInvalidError),
        (403, {"error": {"code": 403, "message": "Permission denied"}}, LlmKeyInvalidError),
        (
            400,
            {
                "error": {
                    "code": 400,
                    "message": "API key not valid.",
                    "status": "INVALID_ARGUMENT",
                    "details": [{"reason": "API_KEY_INVALID"}],
                }
            },
            LlmKeyInvalidError,
        ),
        (
            400,
            {"error": {"code": 400, "message": "Invalid API key passed.", "status": "INVALID"}},
            LlmKeyInvalidError,
        ),
        (
            400,
            {
                "error": {
                    "code": 400,
                    "message": "Invalid JSON payload received.",
                    "status": "INVALID_ARGUMENT",
                }
            },
            LlmUnavailableError,
        ),
        (
            404,
            {"error": {"code": 404, "message": "Model not found.", "status": "NOT_FOUND"}},
            LlmUnavailableError,
        ),
    ],
)
def test_gemini_api_error_classification(monkeypatch, code, payload, expected):
    exc = genai_errors.APIError(code, payload)

    class BrokenModels:
        def get(self, model: str) -> object:
            raise exc

    class BrokenGenaiClient:
        models = BrokenModels()

    client = GeminiClient(model="gemini-3.8-flash", timeout_seconds=1.0)
    monkeypatch.setattr(client, "_build_client", lambda api_key: BrokenGenaiClient())
    with pytest.raises(expected):
        client.validate_key(VALID_KEY)


def test_validate_key_uses_models_get_not_generate_content(monkeypatch):
    called: list[str] = []

    class RecordingModels:
        def get(self, model: str) -> object:
            called.append(model)
            return object()

        def generate_content(self, **kwargs: object) -> object:
            raise AssertionError("validate_key não deve chamar generate_content")

    class RecordingClient:
        models = RecordingModels()

    client = GeminiClient(model="gemini-3.8-flash", timeout_seconds=1.0)
    monkeypatch.setattr(client, "_build_client", lambda api_key: RecordingClient())
    client.validate_key(VALID_KEY)
    assert called == ["gemini-3.8-flash"]


def test_gemini_error_logged_without_key(monkeypatch, caplog):
    class BrokenModels:
        def get(self, model: str) -> object:
            raise genai_errors.APIError(
                404, {"error": {"code": 404, "message": "Not found", "status": "NOT_FOUND"}}
            )

    class BrokenGenaiClient:
        models = BrokenModels()

    client = GeminiClient(model="gemini-3.8-flash", timeout_seconds=1.0)
    monkeypatch.setattr(client, "_build_client", lambda api_key: BrokenGenaiClient())

    with caplog.at_level(logging.WARNING):
        with pytest.raises(LlmUnavailableError):
            client.validate_key(VALID_KEY)

    assert "APIError" in caplog.text
    assert "404" in caplog.text
    assert "NOT_FOUND" in caplog.text
    assert "modelo não encontrado" in caplog.text.lower()
    assert VALID_KEY not in caplog.text


def test_gemini_timeout_logged_without_key(monkeypatch, caplog):
    class TimeoutModels:
        def get(self, model: str) -> object:
            raise TimeoutError("timed out")

    class TimeoutClient:
        models = TimeoutModels()

    client = GeminiClient(model="gemini-3.8-flash", timeout_seconds=1.0)
    monkeypatch.setattr(client, "_build_client", lambda api_key: TimeoutClient())

    with caplog.at_level(logging.WARNING):
        with pytest.raises(LlmUnavailableError):
            client.validate_key(VALID_KEY)

    assert "TimeoutError" in caplog.text
    assert VALID_KEY not in caplog.text


def test_generate_json_uses_minimal_thinking(monkeypatch):
    from google.genai import types

    captured_configs: list[types.GenerateContentConfig] = []

    class FakeResponse:
        parsed = None
        text = '{"choice": "default"}'

    class RecordingModels:
        def generate_content(
            self,
            model: str,
            contents: str,
            config: types.GenerateContentConfig,
        ) -> FakeResponse:
            captured_configs.append(config)
            return FakeResponse()

    class RecordingClient:
        models = RecordingModels()

    class DummyChoice(BaseModel):
        choice: str

    client = GeminiClient(model="gemini-3.8-flash", timeout_seconds=1.0)
    monkeypatch.setattr(client, "_build_client", lambda api_key: RecordingClient())
    client.generate_json(
        api_key=VALID_KEY,
        system="sys",
        prompt="usr",
        schema=DummyChoice,
        max_output_tokens=100,
    )

    assert len(captured_configs) == 1
    thinking = captured_configs[0].thinking_config
    assert thinking is not None
    assert thinking.thinking_level == types.ThinkingLevel.MINIMAL


def test_generate_json_respects_thinking_level_and_off(monkeypatch):
    from google.genai import types

    class DummyChoice(BaseModel):
        choice: str

    captured_configs: list[types.GenerateContentConfig] = []

    class FakeResponse:
        parsed = None
        text = '{"choice": "default"}'

    class RecordingModels:
        def generate_content(
            self,
            model: str,
            contents: str,
            config: types.GenerateContentConfig,
        ) -> FakeResponse:
            captured_configs.append(config)
            return FakeResponse()

    class RecordingClient:
        models = RecordingModels()

    low_client = GeminiClient(
        model="gemini-3.5-flash-lite", timeout_seconds=1.0, thinking_level="low"
    )
    monkeypatch.setattr(low_client, "_build_client", lambda api_key: RecordingClient())
    low_client.generate_json(
        api_key=VALID_KEY, system="sys", prompt="usr", schema=DummyChoice, max_output_tokens=100
    )

    off_client = GeminiClient(
        model="gemini-3.5-flash-lite", timeout_seconds=1.0, thinking_level="off"
    )
    monkeypatch.setattr(off_client, "_build_client", lambda api_key: RecordingClient())
    off_client.generate_json(
        api_key=VALID_KEY, system="sys", prompt="usr", schema=DummyChoice, max_output_tokens=100
    )

    assert captured_configs[0].thinking_config is not None
    assert captured_configs[0].thinking_config.thinking_level == types.ThinkingLevel.LOW
    assert captured_configs[1].thinking_config is None


def test_generate_json_retries_without_thinking_on_400_and_remembers(monkeypatch):
    from google.genai import types

    class DummyChoice(BaseModel):
        choice: str

    captured_configs: list[types.GenerateContentConfig] = []

    class FakeResponse:
        parsed = None
        text = '{"choice": "default"}'

    class ThinkingRejectingModels:
        def generate_content(
            self,
            model: str,
            contents: str,
            config: types.GenerateContentConfig,
        ) -> FakeResponse:
            captured_configs.append(config)
            if config.thinking_config is not None:
                raise genai_errors.APIError(
                    400,
                    {
                        "error": {
                            "code": 400,
                            "message": "Thinking level MINIMAL is not supported for this model",
                            "status": "INVALID_ARGUMENT",
                        }
                    },
                )
            return FakeResponse()

    class FakeClient:
        models = ThinkingRejectingModels()

    client = GeminiClient(model="gemini-3.8-flash", timeout_seconds=1.0)
    monkeypatch.setattr(client, "_build_client", lambda api_key: FakeClient())

    first = client.generate_json(
        api_key=VALID_KEY, system="sys", prompt="usr", schema=DummyChoice, max_output_tokens=100
    )
    second = client.generate_json(
        api_key=VALID_KEY, system="sys", prompt="usr", schema=DummyChoice, max_output_tokens=100
    )

    assert isinstance(first, DummyChoice)
    assert isinstance(second, DummyChoice)
    # 1a chamada tentou com thinking_config, falhou 400 e repetiu sem; 2a já foi sem.
    assert len(captured_configs) == 3
    assert captured_configs[0].thinking_config is not None
    assert captured_configs[1].thinking_config is None
    assert captured_configs[2].thinking_config is None


def test_generate_json_does_not_retry_non_thinking_400(monkeypatch):
    from google.genai import types

    class DummyChoice(BaseModel):
        choice: str

    calls = 0

    class BadRequestModels:
        def generate_content(
            self,
            model: str,
            contents: str,
            config: types.GenerateContentConfig,
        ) -> object:
            nonlocal calls
            calls += 1
            raise genai_errors.APIError(
                400,
                {
                    "error": {
                        "code": 400,
                        "message": "Invalid JSON schema",
                        "status": "INVALID_ARGUMENT",
                    }
                },
            )

    class FakeClient:
        models = BadRequestModels()

    client = GeminiClient(model="gemini-3.5-flash-lite", timeout_seconds=1.0)
    monkeypatch.setattr(client, "_build_client", lambda api_key: FakeClient())

    with pytest.raises(LlmUnavailableError):
        client.generate_json(
            api_key=VALID_KEY, system="sys", prompt="usr", schema=DummyChoice, max_output_tokens=100
        )
    assert calls == 1


def test_create_app_configures_oncall_logging_without_duplicating_handlers(settings):
    pkg_logger = logging.getLogger("oncall_quest")
    original_handlers = list(pkg_logger.handlers)
    original_level = pkg_logger.level
    pkg_logger.handlers.clear()
    try:
        create_app(_llm_settings(settings), gemini=FakeGeminiClient())
        create_app(_llm_settings(settings), gemini=FakeGeminiClient())
        assert pkg_logger.level == logging.INFO
        assert len(pkg_logger.handlers) == 1
    finally:
        pkg_logger.handlers[:] = original_handlers
        pkg_logger.setLevel(original_level)


def test_post_llm_key_gemini_failure_returns_502(settings):
    class FailingGeminiClient(FakeGeminiClient):
        def validate_key(self, api_key: str) -> None:
            raise LlmUnavailableError("Gemini fora do ar")

    app = create_app(_llm_settings(settings), gemini=FailingGeminiClient())
    with TestClient(app) as client:
        sid = _start(client)
        r = client.post(f"/api/sessions/{sid}/llm-key", json={"api_key": VALID_KEY})
        assert r.status_code == 502
        assert r.json() == {
            "error": "Não consegui falar com o Gemini agora. Tente de novo em instantes."
        }


@pytest.mark.integration
def test_real_key_validates():
    api_key = os.getenv("GEMINI_TEST_KEY")
    if not api_key:
        pytest.skip("GEMINI_TEST_KEY ausente")
    client = GeminiClient(model="gemini-3.8-flash", timeout_seconds=10.0)
    client.validate_key(api_key)

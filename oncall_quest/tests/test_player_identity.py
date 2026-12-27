"""Testes de UUIDv7 da partida e nome opcional do jogador (`SessionPlayer`)."""

import sqlite3
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel
from sqlalchemy import inspect

from oncall_quest.backend.db.database import Database
from oncall_quest.backend.db.tables import GameSession, SessionPlayer
from oncall_quest.backend.main import create_app
from oncall_quest.backend.services.judge import JudgeResponse
from oncall_quest.backend.services.llm import GeminiClient
from oncall_quest.backend.settings import Settings

FIXTURES = Path(__file__).parent / "fixtures"


class _RecordingGeminiClient(GeminiClient):
    """Cliente Gemini falso que registra prompts para garantir ausência do nome do jogador."""

    def __init__(self) -> None:
        """Inicializa sem rede e prepara lista de prompts capturados."""
        super().__init__(model="gemini-fake", timeout_seconds=1.0)
        self.prompts: list[str] = []

    def generate_json(
        self,
        api_key: str,
        system: str,
        prompt: str,
        schema: type[BaseModel],
        max_output_tokens: int,
        temperature: float | None = None,
    ) -> BaseModel:
        """Guarda system e prompt e devolve resposta vazia válida."""
        self.prompts.append(f"{system}\n{prompt}")
        if schema is JudgeResponse:
            return JudgeResponse(verdicts=[])
        return schema.model_validate(
            {
                "headline": "Plantão concluído.",
                "strengths": [],
                "gaps": [],
                "conduct": [],
                "study": [],
            }
        )


def test_session_id_is_uuid7(client: TestClient) -> None:
    """Partida nova gera UUIDv7 em hexadecimal (32 chars)."""
    resp = client.post("/api/sessions", json={"scenario_id": "graph"})
    assert resp.status_code == 201
    sid = resp.json()["session_id"]
    assert len(sid) == 32
    assert uuid.UUID(sid).version == 7


def test_player_name_normalized_and_returned_in_state_and_recording(client: TestClient) -> None:
    """Espaços extras são normalizados e o nome sai em `/sessions/{id}` e `/recording`."""
    resp = client.post(
        "/api/sessions",
        json={"scenario_id": "graph", "player_name": "   Ana   Silva  "},
    )
    assert resp.status_code == 201
    sid = resp.json()["session_id"]

    state = client.get(f"/api/sessions/{sid}")
    assert state.status_code == 200
    assert state.json()["player_name"] == "Ana Silva"

    rec = client.get(f"/api/sessions/{sid}/recording")
    assert rec.status_code == 200
    assert rec.json()["player_name"] == "Ana Silva"


@pytest.mark.parametrize("raw_name", [None, "", "     "])
def test_player_name_missing_or_blank_becomes_null_without_row(
    tmp_path: Path, frontend_dir: Path, raw_name: str | None
) -> None:
    """Ausente ou só espaços vira `null` e não cria linha em `SessionPlayer`."""
    db_url = f"sqlite:///{tmp_path / 'blank.db'}"
    settings = Settings(database_url=db_url, scenarios_dir=FIXTURES, frontend_dir=frontend_dir)
    payload: dict[str, object] = {"scenario_id": "graph"}
    if raw_name is not None:
        payload["player_name"] = raw_name

    with TestClient(create_app(settings)) as c:
        sid = c.post("/api/sessions", json=payload).json()["session_id"]
        assert c.get(f"/api/sessions/{sid}").json()["player_name"] is None
        assert c.get(f"/api/sessions/{sid}/recording").json()["player_name"] is None

    db = Database(db_url)
    with db.session() as session:
        assert session.get(SessionPlayer, sid) is None


@pytest.mark.parametrize(
    "bad_name",
    [
        "A" * 41,
        "Ana\nSilva",
        "Ana\tSilva",
        "Ana\x00Silva",
    ],
)
def test_player_name_invalid_returns_422_without_echo(client: TestClient, bad_name: str) -> None:
    """Nome > 40 caracteres ou com caractere de controle dá 422 sem ecoar o valor."""
    resp = client.post(
        "/api/sessions",
        json={"scenario_id": "graph", "player_name": bad_name},
    )
    assert resp.status_code == 422
    assert resp.json()["details"][0]["field"] == "body.player_name"
    assert resp.json()["details"][0]["message"].startswith("Nome ")
    assert bad_name not in resp.text


def test_legacy_uuid4_session_without_player_row_opens(tmp_path: Path, frontend_dir: Path) -> None:
    """Partida antiga com id UUIDv4 e sem linha em `SessionPlayer` abre normalmente."""
    db_path = tmp_path / "legacy.db"
    db_url = f"sqlite:///{db_path}"
    legacy_id = uuid.uuid4().hex
    conn = sqlite3.connect(db_path)
    conn.executescript(
        f"""
        CREATE TABLE gamesession (
            id TEXT PRIMARY KEY,
            scenario_id TEXT NOT NULL,
            stack TEXT NOT NULL DEFAULT 'python',
            created_at TEXT NOT NULL
        );
        INSERT INTO gamesession (id, scenario_id, stack, created_at)
        VALUES ('{legacy_id}', 'graph', 'python', '2026-12-27T10:00:00');
        """
    )
    conn.close()

    settings = Settings(database_url=db_url, scenarios_dir=FIXTURES, frontend_dir=frontend_dir)
    with TestClient(create_app(settings)) as c:
        tables = set(inspect(Database(db_url).engine).get_table_names())
        assert "sessionplayer" in tables
        state = c.get(f"/api/sessions/{legacy_id}")
        assert state.status_code == 200
        assert state.json()["player_name"] is None
        rec = c.get(f"/api/sessions/{legacy_id}/recording")
        assert rec.status_code == 200
        assert rec.json()["player_name"] is None

    with Database(db_url).session() as db:
        assert db.get(GameSession, legacy_id) is not None


def test_player_name_never_sent_to_judge_or_report_llm(tmp_path: Path, frontend_dir: Path) -> None:
    """O nome do jogador não pode aparecer no prompt enviado ao juiz nem ao relatório."""
    fake_gemini = _RecordingGeminiClient()
    secret_name = "Mariana Segredo"
    settings = Settings(
        database_url="sqlite://",
        scenarios_dir=FIXTURES,
        frontend_dir=frontend_dir,
        llm_default_api_key="AIza-fake-default",
    )
    with TestClient(create_app(settings, gemini=fake_gemini)) as c:
        sid = c.post(
            "/api/sessions",
            json={"scenario_id": "graph", "round_id": "r02", "player_name": secret_name},
        ).json()["session_id"]
        turn = c.post(
            f"/api/sessions/{sid}/rounds/r02/turns",
            json={"action_id": "a-flag", "text": "Desligar a flag"},
        )
        assert turn.status_code == 200
        assert turn.json()["result"] is not None

    assert len(fake_gemini.prompts) >= 1
    for prompt in fake_gemini.prompts:
        assert secret_name not in prompt

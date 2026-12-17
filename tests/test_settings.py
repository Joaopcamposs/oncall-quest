"""Leitura das variáveis de ambiente do contrato."""

from pathlib import Path

import pytest

from oncall.settings import Settings

VARIABLES = (
    "DATABASE_URL",
    "DB_SCHEMA",
    "SCENARIOS_DIR",
    "FRONTEND_DIR",
    "CORS_ORIGINS",
    "LLM_KEY_SECRET",
    "LLM_MODEL",
    "LLM_THINKING_LEVEL",
    "LLM_TIMEOUT_SECONDS",
    "LLM_MAX_CALLS_PER_SESSION",
)


@pytest.fixture(autouse=True)
def clean_env(monkeypatch, tmp_path):
    """Sem variáveis do contrato e sem `.env` (o diretório de execução é um temporário vazio)."""
    for name in VARIABLES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)


def test_defaults_follow_the_contract():
    settings = Settings.from_env()
    assert settings.database_url == "sqlite:///data/oncall.db"
    assert settings.db_schema == "oncall"
    assert settings.scenarios_dir == Path("scenarios")
    assert settings.frontend_dir == Path("frontend/dist")
    assert settings.cors_origins == ()
    assert settings.llm_key_secret is None
    assert settings.llm_model == "gemini-3.5-flash-lite"
    assert settings.llm_thinking_level == "minimal"
    assert settings.llm_timeout_seconds == 15.0
    assert settings.llm_max_calls_per_session == 150


def test_reads_environment(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@host/db")
    monkeypatch.setenv("DB_SCHEMA", "outro")
    monkeypatch.setenv("SCENARIOS_DIR", "/conteudo")
    monkeypatch.setenv("FRONTEND_DIR", "build")
    monkeypatch.setenv("CORS_ORIGINS", " http://a.test , ,http://b.test ")
    monkeypatch.setenv("LLM_KEY_SECRET", "segredo-qualquer")
    monkeypatch.setenv("LLM_MODEL", "gemini-custom")
    monkeypatch.setenv("LLM_THINKING_LEVEL", "LOW")
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "3.5")
    monkeypatch.setenv("LLM_MAX_CALLS_PER_SESSION", "42")
    settings = Settings.from_env()
    assert settings.database_url == "postgresql://u:p@host/db"
    assert settings.db_schema == "outro"
    assert settings.scenarios_dir == Path("/conteudo")
    assert settings.frontend_dir == Path("build")
    assert settings.cors_origins == ("http://a.test", "http://b.test")
    assert settings.llm_key_secret == "segredo-qualquer"
    assert settings.llm_model == "gemini-custom"
    assert settings.llm_thinking_level == "low"
    assert settings.llm_timeout_seconds == 3.5
    assert settings.llm_max_calls_per_session == 42


def test_empty_variable_falls_back_to_default(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "")
    assert Settings.from_env().database_url == "sqlite:///data/oncall.db"


def test_reads_dotenv_from_working_directory(tmp_path):
    (tmp_path / ".env").write_text("SCENARIOS_DIR=do-dotenv\n")
    assert Settings.from_env().scenarios_dir == Path("do-dotenv")

"""Configuração lida do ambiente (`.env`), centralizada e imutável."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import find_dotenv, load_dotenv

DEFAULT_DATABASE_URL = "sqlite:///data/oncall.db"
DEFAULT_DB_SCHEMA = "oncall"
DEFAULT_SCENARIOS_DIR = "oncall_quest/scenarios"
DEFAULT_FRONTEND_DIR = "oncall_quest/frontend/dist"
DEFAULT_LLM_MODEL = "gemini-3.5-flash-lite"
DEFAULT_LLM_THINKING_LEVEL = "low"
DEFAULT_LLM_TIMEOUT_SECONDS = 30.0


@dataclass(frozen=True, slots=True)
class Settings:
    """Valores de configuração da aplicação (variáveis do contrato, oncall_quest/docs/CONTRACT.md).

    Caminhos relativos partem do diretório de execução (a raiz do projeto), nunca do arquivo
    do código: o pacote pode estar instalado fora da raiz.
    """

    # SQLite em arquivo no desenvolvimento; Postgres (`postgresql://...`) em produção.
    # `sqlite://` (sem arquivo) é um banco em memória, usado nos testes.
    database_url: str = DEFAULT_DATABASE_URL
    # Schema das tabelas no Postgres (o banco pode ser dividido com outros apps); SQLite ignora.
    db_schema: str = DEFAULT_DB_SCHEMA
    scenarios_dir: Path = Path(DEFAULT_SCENARIOS_DIR)
    # Pasta do build estático do front, servida pela API na raiz (`/`).
    frontend_dir: Path = Path(DEFAULT_FRONTEND_DIR)
    # Origens extras liberadas no CORS (vazio = mesma origem apenas).
    cors_origins: tuple[str, ...] = ()
    # Segredo do servidor para cifrar chaves Gemini dos jogadores; vazio desliga o recurso.
    llm_key_secret: str | None = None
    # Chave Gemini padrão do servidor (opcional); usada quando o jogador não informa a própria.
    llm_default_api_key: str | None = None
    # Modelo Gemini padrão usado pelo juiz na correção das rodadas.
    llm_model: str = DEFAULT_LLM_MODEL
    # Nível de raciocínio enviado ao Gemini (`minimal`, `low`, `medium`, `high`, `off`).
    llm_thinking_level: str = DEFAULT_LLM_THINKING_LEVEL
    # Tempo máximo por chamada ao Gemini em segundos.
    llm_timeout_seconds: float = DEFAULT_LLM_TIMEOUT_SECONDS

    @classmethod
    def from_env(cls) -> Settings:
        """Carrega o `.env` do diretório de execução (se existir) e monta a configuração."""
        load_dotenv(find_dotenv(usecwd=True))
        timeout_raw = os.getenv("LLM_TIMEOUT_SECONDS")
        return cls(
            database_url=os.getenv("DATABASE_URL") or DEFAULT_DATABASE_URL,
            db_schema=os.getenv("DB_SCHEMA") or DEFAULT_DB_SCHEMA,
            scenarios_dir=Path(os.getenv("SCENARIOS_DIR") or DEFAULT_SCENARIOS_DIR),
            frontend_dir=Path(os.getenv("FRONTEND_DIR") or DEFAULT_FRONTEND_DIR),
            cors_origins=tuple(
                origin.strip()
                for origin in os.getenv("CORS_ORIGINS", "").split(",")
                if origin.strip()
            ),
            llm_key_secret=os.getenv("LLM_KEY_SECRET") or None,
            llm_default_api_key=os.getenv("LLM_DEFAULT_API_KEY") or None,
            llm_model=os.getenv("LLM_MODEL") or DEFAULT_LLM_MODEL,
            llm_thinking_level=(os.getenv("LLM_THINKING_LEVEL") or DEFAULT_LLM_THINKING_LEVEL)
            .strip()
            .lower(),
            llm_timeout_seconds=(
                float(timeout_raw) if timeout_raw else DEFAULT_LLM_TIMEOUT_SECONDS
            ),
        )

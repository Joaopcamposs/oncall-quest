"""Configuração do módulo lida do ambiente, com caminhos relativos ao diretório de execução."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import find_dotenv, load_dotenv

DEFAULT_DATABASE_URL = "sqlite:///data/oncall.db"
DEFAULT_DB_SCHEMA = "oncall_review"
DEFAULT_SCENARIOS_DIR = "oncall_review/scenarios"
DEFAULT_FRONTEND_DIR = "oncall_review/frontend/dist"


@dataclass(frozen=True, slots=True)
class Settings:
    """Valores de configuração do módulo OnCall Review.

    Usa `REVIEW_DB_SCHEMA` (e não `DB_SCHEMA`, que pertence ao `oncall_quest`) para garantir
    que as tabelas do módulo fiquem sempre no schema `oncall_review` no Postgres.
    """

    database_url: str = DEFAULT_DATABASE_URL
    db_schema: str = DEFAULT_DB_SCHEMA
    scenarios_dir: Path = Path(DEFAULT_SCENARIOS_DIR)
    frontend_dir: Path = Path(DEFAULT_FRONTEND_DIR)
    cors_origins: tuple[str, ...] = ()

    @classmethod
    def from_env(cls) -> Settings:
        """Carrega o `.env` do diretório de execução (se existir) e monta a configuração."""
        load_dotenv(find_dotenv(usecwd=True))
        return cls(
            database_url=os.getenv("DATABASE_URL") or DEFAULT_DATABASE_URL,
            db_schema=os.getenv("REVIEW_DB_SCHEMA") or DEFAULT_DB_SCHEMA,
            scenarios_dir=Path(os.getenv("REVIEW_SCENARIOS_DIR") or DEFAULT_SCENARIOS_DIR),
            frontend_dir=Path(os.getenv("REVIEW_FRONTEND_DIR") or DEFAULT_FRONTEND_DIR),
            cors_origins=tuple(
                origin.strip()
                for origin in os.getenv("CORS_ORIGINS", "").split(",")
                if origin.strip()
            ),
        )

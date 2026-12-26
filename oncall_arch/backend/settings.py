"""Configuração do módulo. Caminhos relativos ao diretório de execução, nunca a `__file__`."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import find_dotenv, load_dotenv

DEFAULT_DATABASE_URL = "sqlite:///data/oncall.db"
DEFAULT_DB_SCHEMA = "oncall_arch"
DEFAULT_SCENARIOS_DIR = Path("oncall_arch/scenarios")
DEFAULT_FRONTEND_DIR = Path("oncall_arch/frontend/dist")


@dataclass(frozen=True, slots=True)
class Settings:
    """Valores de configuração do módulo OnCall Arch."""

    scenarios_dir: Path = DEFAULT_SCENARIOS_DIR
    frontend_dir: Path = DEFAULT_FRONTEND_DIR
    database_url: str = DEFAULT_DATABASE_URL
    db_schema: str = DEFAULT_DB_SCHEMA

    @classmethod
    def from_env(cls) -> Settings:
        """Carrega o `.env` do diretório de execução (se existir) e monta a configuração."""
        load_dotenv(find_dotenv(usecwd=True))
        return cls(
            scenarios_dir=DEFAULT_SCENARIOS_DIR,
            frontend_dir=DEFAULT_FRONTEND_DIR,
            database_url=os.getenv("DATABASE_URL") or DEFAULT_DATABASE_URL,
            db_schema=os.getenv("ARCH_DB_SCHEMA") or DEFAULT_DB_SCHEMA,
        )

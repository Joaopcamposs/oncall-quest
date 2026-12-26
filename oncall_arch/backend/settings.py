"""Configuração do módulo. Caminhos relativos ao diretório de execução, nunca a `__file__`."""

import os
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_DATABASE_URL = "sqlite:///data/oncall.db"
DEFAULT_DB_SCHEMA = "oncall_arch"


def _default_database_url() -> str:
    """Lê `DATABASE_URL` do ambiente, com SQLite local como padrão."""
    return os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)


def _default_db_schema() -> str:
    """Lê `ARCH_DB_SCHEMA` do ambiente; no Postgres isola as tabelas do módulo."""
    return os.environ.get("ARCH_DB_SCHEMA", DEFAULT_DB_SCHEMA)


@dataclass(frozen=True, slots=True)
class Settings:
    """Valores de configuração do módulo."""

    scenarios_dir: Path = Path("oncall_arch/scenarios")
    frontend_dir: Path = Path("oncall_arch/frontend/dist")
    database_url: str = field(default_factory=_default_database_url)
    db_schema: str = field(default_factory=_default_db_schema)

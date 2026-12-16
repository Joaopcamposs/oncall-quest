"""Configuração lida do ambiente (`.env`), centralizada e imutável."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import find_dotenv, load_dotenv

DEFAULT_DATABASE_URL = "sqlite:///data/oncall.db"
DEFAULT_DB_SCHEMA = "oncall"
DEFAULT_SCENARIOS_DIR = "scenarios"
DEFAULT_FRONTEND_DIR = "frontend/dist"


@dataclass(frozen=True, slots=True)
class Settings:
    """Valores de configuração da aplicação (variáveis do contrato, docs/CONTRACT.md).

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

    @classmethod
    def from_env(cls) -> Settings:
        """Carrega o `.env` do diretório de execução (se existir) e monta a configuração."""
        load_dotenv(find_dotenv(usecwd=True))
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
        )

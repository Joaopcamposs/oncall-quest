"""Configuração lida do ambiente (valores no docker-compose.yml)."""

import os
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Settings:
    """Endereços do banco de dados, da fila e do banco parceiro."""

    database_url: str
    redis_url: str
    bank_url: str

    @staticmethod
    def from_env() -> "Settings":
        """Monta a configuração com as variáveis do processo."""
        return Settings(
            database_url=os.environ["DATABASE_URL"],
            redis_url=os.environ["REDIS_URL"],
            bank_url=os.environ.get("BANK_URL", "http://banco:8000"),
        )

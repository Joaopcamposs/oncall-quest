"""Configuração lida do ambiente (valores no docker-compose.yml)."""

import os
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Settings:
    """Endereços dos serviços e tamanho do pool do banco."""

    database_url: str
    redis_url: str
    freight_url: str
    db_pool_size: int
    db_max_overflow: int
    db_pool_timeout: float

    @staticmethod
    def from_env() -> "Settings":
        """Monta a configuração com as variáveis do processo."""
        return Settings(
            database_url=os.environ["DATABASE_URL"],
            redis_url=os.environ["REDIS_URL"],
            freight_url=os.environ.get("FREIGHT_URL", "http://frete:8000"),
            db_pool_size=int(os.environ.get("DB_POOL_SIZE", "5")),
            db_max_overflow=int(os.environ.get("DB_MAX_OVERFLOW", "3")),
            db_pool_timeout=float(os.environ.get("DB_POOL_TIMEOUT", "3")),
        )

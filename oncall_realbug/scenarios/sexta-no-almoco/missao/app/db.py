"""Conexão com o Postgres: um engine por processo e uma sessão por requisição."""

from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.settings import Settings


class Database:
    """Engine e fábrica de sessões."""

    def __init__(self, settings: Settings) -> None:
        """Cria o engine; as conexões só abrem no primeiro uso."""
        self.engine = create_engine(
            settings.database_url,
            pool_size=settings.db_pool_size,
            max_overflow=settings.db_max_overflow,
            pool_timeout=settings.db_pool_timeout,
            pool_pre_ping=True,
        )
        self.sessions = sessionmaker(self.engine, expire_on_commit=False)

    def session(self) -> Iterator[Session]:
        """Sessão que fecha sozinha ao fim do uso."""
        with self.sessions() as session:
            yield session

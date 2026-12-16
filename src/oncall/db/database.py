"""Conexão com o banco: engine e sessões, criados na fábrica da aplicação (nunca no import)."""

from pathlib import Path

from sqlalchemy import Engine
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, create_engine

from oncall.db.tables import metadata

# `postgresql://` usa o psycopg 3 (dependência `psycopg[binary]`) no SQLAlchemy 2.1.
SQLITE_PREFIX = "sqlite:///"
IN_MEMORY_URLS = ("sqlite://", f"{SQLITE_PREFIX}:memory:")


class Database:
    """Dono do engine. Uma instância por aplicação, guardada em `app.state`.

    `sqlite://` (memória) serve só a testes sem concorrência: o banco vive numa única conexão
    compartilhada entre as threads. Concorrência real exige SQLite em arquivo ou Postgres.
    """

    def __init__(self, url: str) -> None:
        """Abre o banco: SQLite (arquivo ou memória) em desenvolvimento, Postgres em produção."""
        self.engine: Engine
        if url in IN_MEMORY_URLS:
            # Só para testes sem concorrência: as threads dividem uma única conexão, então não
            # há isolamento entre requisições simultâneas. Para concorrência, use arquivo.
            self.engine = create_engine(
                url, connect_args={"check_same_thread": False}, poolclass=StaticPool
            )
        elif url.startswith(SQLITE_PREFIX):
            Path(url.removeprefix(SQLITE_PREFIX)).parent.mkdir(parents=True, exist_ok=True)
            # O servidor atende em threads diferentes; a sessão, porém, é uma por operação.
            self.engine = create_engine(url, connect_args={"check_same_thread": False})
        else:
            # `pool_pre_ping`: o Postgres serverless (Neon) hiberna e derruba conexões ociosas.
            self.engine = create_engine(url, pool_pre_ping=True)

    def create_tables(self) -> None:
        """Cria as tabelas que faltam (sem migrações: o banco guarda só partidas descartáveis)."""
        metadata.create_all(self.engine)

    def session(self) -> Session:
        """Abre uma sessão; quem chama é responsável por fechá-la (`with`)."""
        return Session(self.engine, expire_on_commit=False)

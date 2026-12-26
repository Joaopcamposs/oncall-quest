"""Conexão com o banco: SQLite local ou Postgres com schema isolado e pool enxuto."""

from pathlib import Path

from sqlalchemy import Engine, create_engine, func, make_url, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from sqlalchemy.schema import CreateSchema

from oncall_review.backend.db.tables import metadata
from oncall_review.backend.settings import DEFAULT_DB_SCHEMA

SQLITE_PREFIX = "sqlite:///"
IN_MEMORY_URLS = ("sqlite://", f"{SQLITE_PREFIX}:memory:")

# Limite de contrato (docs/MODULES.md): no máximo 3 conexões por processo no módulo novo.
POOL_SIZE = 1
MAX_OVERFLOW = 2
# Trava consultiva exclusiva do módulo para evitar corrida na criação das tabelas entre réplicas.
CREATE_TABLES_LOCK = 2026122502


class Database:
    """Dono do engine SQLAlchemy; uma instância por aplicação em `app.state`."""

    def __init__(self, url: str, schema: str = DEFAULT_DB_SCHEMA) -> None:
        """Abre SQLite em desenvolvimento/testes ou Postgres em produção."""
        self.engine: Engine
        self.schema: str | None = None
        if url in IN_MEMORY_URLS:
            # Em memória, StaticPool mantém o banco acessível entre chamadas no mesmo teste.
            self.engine = create_engine(
                url, connect_args={"check_same_thread": False}, poolclass=StaticPool
            )
        elif url.startswith(SQLITE_PREFIX):
            Path(url.removeprefix(SQLITE_PREFIX)).parent.mkdir(parents=True, exist_ok=True)
            self.engine = create_engine(url, connect_args={"check_same_thread": False})
        else:
            self.schema = schema
            self.engine = create_engine(
                make_url(url).set(drivername="postgresql+psycopg"),
                pool_size=POOL_SIZE,
                max_overflow=MAX_OVERFLOW,
                pool_pre_ping=True,
                # Pooler do Supabase em modo transaction não aceita prepared statements.
                connect_args={"prepare_threshold": None},
                # Escreve o schema em cada query; não usa `search_path`.
                execution_options={"schema_translate_map": {None: schema}},
            )

    def create_tables(self) -> None:
        """Cria o schema (no Postgres) e as tabelas prefixadas `review_*` se faltarem."""
        with self.engine.begin() as connection:
            if self.schema is not None:
                connection.execute(select(func.pg_advisory_xact_lock(CREATE_TABLES_LOCK)))
                connection.execute(CreateSchema(self.schema, if_not_exists=True))
            metadata.create_all(connection)

    def session(self) -> Session:
        """Abre uma sessão; o chamador deve fechá-la via gerenciador de contexto."""
        return Session(self.engine, expire_on_commit=False)

"""Conexão com o banco do módulo: SQLite local ou Postgres com schema isolado."""

from pathlib import Path

from sqlalchemy import Connection, Engine, create_engine, func, inspect, make_url, select, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from sqlalchemy.schema import CreateSchema

from oncall_arch.backend.db.tables import arch_metadata
from oncall_arch.backend.settings import DEFAULT_DB_SCHEMA

SQLITE_PREFIX = "sqlite:///"
IN_MEMORY_URLS = ("sqlite://", f"{SQLITE_PREFIX}:memory:")

# Limite de 3 conexões por processo conforme docs/MODULES.md.
POOL_SIZE = 1
MAX_OVERFLOW = 2
# Trava fixa exclusiva do oncall_arch para evitar criação simultânea das tabelas no Postgres.
CREATE_TABLES_LOCK = 20261221


class Database:
    """Dono do engine SQLAlchemy; uma instância por aplicação, guardada em `app.state`."""

    def __init__(self, url: str, schema: str = DEFAULT_DB_SCHEMA) -> None:
        """Abre SQLite (memória ou arquivo) ou Postgres no schema exclusivo do módulo."""
        self.engine: Engine
        self.schema: str | None = None
        if url in IN_MEMORY_URLS:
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
                connect_args={"prepare_threshold": None},
                execution_options={"schema_translate_map": {None: schema}},
            )

    def create_tables(self) -> None:
        """Cria o schema (no Postgres) e as tabelas `arch_*` que ainda não existem."""
        with self.engine.begin() as connection:
            if self.schema is not None:
                connection.execute(select(func.pg_advisory_xact_lock(CREATE_TABLES_LOCK)))
                connection.execute(CreateSchema(self.schema, if_not_exists=True))
            arch_metadata.create_all(connection)
            self._ensure_column(
                connection, "arch_round_results", "commitments_json", "TEXT NOT NULL DEFAULT '{}'"
            )
            self._ensure_column(
                connection,
                "arch_round_results",
                "expired_notices_json",
                "TEXT NOT NULL DEFAULT '[]'",
            )

    def _ensure_column(
        self, connection: Connection, table: str, column: str, ddl_type: str
    ) -> None:
        """Adiciona uma coluna de forma idempotente em bancos locais já existentes."""
        columns = {
            col["name"] for col in inspect(connection).get_columns(table, schema=self.schema)
        }
        if column in columns:
            return
        preparer = connection.dialect.identifier_preparer
        table_ref = f"{preparer.quote(self.schema)}.{table}" if self.schema is not None else table
        connection.execute(text(f"ALTER TABLE {table_ref} ADD COLUMN {column} {ddl_type}"))

    def session(self) -> Session:
        """Abre uma sessão nova; quem chama fecha com `with`."""
        return Session(self.engine, expire_on_commit=False)

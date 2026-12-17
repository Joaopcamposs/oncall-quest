"""Conexão com o banco: engine e sessões, criados na fábrica da aplicação (nunca no import)."""

from pathlib import Path

from sqlalchemy import Connection, Engine, func, inspect, make_url, select, text
from sqlalchemy.pool import StaticPool
from sqlalchemy.schema import CreateSchema
from sqlmodel import Session, create_engine

from oncall.db.tables import metadata
from oncall.settings import DEFAULT_DB_SCHEMA

SQLITE_PREFIX = "sqlite:///"
IN_MEMORY_URLS = ("sqlite://", f"{SQLITE_PREFIX}:memory:")

# Teto de conexões por processo (POOL_SIZE + MAX_OVERFLOW): cada réplica multiplica esse número, e
# o limite é do banco inteiro, dividido com outros apps.
POOL_SIZE = 2
MAX_OVERFLOW = 3
# Número arbitrário e fixo: a trava que impede duas réplicas de criarem as tabelas ao mesmo tempo.
CREATE_TABLES_LOCK = 20261218


class Database:
    """Dono do engine. Uma instância por aplicação, guardada em `app.state`.

    `sqlite://` (memória) serve só a testes sem concorrência: o banco vive numa única conexão
    compartilhada entre as threads. Concorrência real exige SQLite em arquivo ou Postgres.
    """

    def __init__(self, url: str, schema: str = DEFAULT_DB_SCHEMA) -> None:
        """Abre o banco: SQLite (arquivo ou memória) em desenvolvimento, Postgres em produção.

        `schema` vale só no Postgres: todas as tabelas ficam nele, nunca no `public`.
        """
        self.engine: Engine
        self.schema: str | None = None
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
            self.schema = schema
            self.engine = create_engine(
                # Aceita `postgres://` e `postgresql+asyncpg://`: o driver daqui é sempre o psycopg.
                make_url(url).set(drivername="postgresql+psycopg"),
                pool_size=POOL_SIZE,
                max_overflow=MAX_OVERFLOW,
                # O pooler derruba conexões ociosas; confere antes de usar.
                pool_pre_ping=True,
                # O pooler do Supabase em modo transaction não aceita prepared statements.
                connect_args={"prepare_threshold": None},
                # Escreve o schema em cada comando; `search_path` não sobrevive no modo transaction.
                execution_options={"schema_translate_map": {None: schema}},
            )

    def create_tables(self) -> None:
        """Cria as tabelas que faltam (sem migrações: o banco guarda só partidas descartáveis)."""
        with self.engine.begin() as connection:
            if self.schema is not None:
                connection.execute(select(func.pg_advisory_xact_lock(CREATE_TABLES_LOCK)))
                connection.execute(CreateSchema(self.schema, if_not_exists=True))
            metadata.create_all(connection)
            self._ensure_column(
                connection, "gamesession", "stack", "TEXT NOT NULL DEFAULT 'python'"
            )
            self._ensure_column(
                connection, "gamesession", "llm_calls", "INTEGER NOT NULL DEFAULT 0"
            )
            self._ensure_column(connection, "turnlog", "messages_json", "TEXT")
            self._ensure_column(
                connection, "turnlog", "decided_by", "TEXT NOT NULL DEFAULT 'regex'"
            )

    def _ensure_column(
        self, connection: Connection, table: str, column: str, ddl_type: str
    ) -> None:
        """Adiciona uma coluna de forma idempotente em bancos já existentes."""
        columns = {
            col["name"] for col in inspect(connection).get_columns(table, schema=self.schema)
        }
        if column in columns:
            return
        preparer = connection.dialect.identifier_preparer
        table_ref = f"{preparer.quote(self.schema)}.{table}" if self.schema is not None else table
        connection.execute(text(f"ALTER TABLE {table_ref} ADD COLUMN {column} {ddl_type}"))

    def session(self) -> Session:
        """Abre uma sessão; quem chama é responsável por fechá-la (`with`)."""
        return Session(self.engine, expire_on_commit=False)

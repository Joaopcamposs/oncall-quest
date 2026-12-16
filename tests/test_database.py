"""Configuração do banco: SQLite local e Postgres pela mesma `DATABASE_URL`."""

from pathlib import Path

from oncall.db.database import Database
from oncall.db.tables import GameSession


def test_sqlite_file_creates_missing_folder(tmp_path):
    path = tmp_path / "pasta" / "nova" / "oncall.db"
    database = Database(f"sqlite:///{path}")
    database.create_tables()
    with database.session() as db:
        db.add(GameSession(id="s1", scenario_id="mini"))
        db.commit()
    assert Path(path).is_file()
    with database.session() as db:
        assert db.get(GameSession, "s1") is not None


def test_in_memory_database_is_shared_between_sessions():
    database = Database("sqlite://")
    database.create_tables()
    with database.session() as db:
        db.add(GameSession(id="s1", scenario_id="mini"))
        db.commit()
    with database.session() as db:
        assert db.get(GameSession, "s1") is not None


def test_postgres_url_uses_psycopg_driver():
    # Não conecta: o engine é preguiçoso. Garante que o driver instalado atende `postgresql://`.
    database = Database("postgresql://user:pass@localhost:5432/oncall")
    assert database.engine.dialect.driver == "psycopg"

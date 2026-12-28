"""Exclusão manual e limpeza por prazo (90 dias) das partidas gravadas."""

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete as sa_delete
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import Session, col, select

from oncall_quest.backend.db.database import Database
from oncall_quest.backend.db.tables import GameSession, metadata, utc_now
from oncall_quest.backend.services.game import SessionNotFoundError

RETENTION_DAYS = 90
logger = logging.getLogger(__name__)


class SessionRetention:
    """Apaga uma partida por id ou limpa as criadas há mais de `RETENTION_DAYS` dias."""

    def __init__(self, database: Database, retention_days: int = RETENTION_DAYS) -> None:
        """Recebe o banco e o prazo de retenção em dias."""
        self._database = database
        self._retention_days = retention_days

    def delete(self, session_id: str) -> None:
        """Apaga a partida e todas as linhas com `session_id`; 404 se não existir."""
        with self._database.session() as db:
            game_session = self.lock_session(db, session_id)
            if game_session is None:
                raise SessionNotFoundError(session_id)
            self._delete_dependents(db, [session_id])
            db.delete(game_session)
            db.commit()

    def purge_expired(self, now: datetime | None = None) -> int:
        """Apaga partidas criadas há mais de `retention_days` dias, em transação própria.

        Partidas com exatamente `retention_days` dias permanecem. Falhas do banco são
        registradas em log (sem ids nem conteúdo) e não impedem a aplicação de seguir.
        """
        cutoff = self.as_utc(now if now is not None else utc_now()) - timedelta(
            days=self._retention_days
        )
        try:
            with self._database.session() as db:
                rows = db.exec(select(col(GameSession.id), col(GameSession.created_at))).all()
                expired_ids = [
                    session_id
                    for session_id, created_at in rows
                    if self.as_utc(created_at) < cutoff
                ]
                if not expired_ids:
                    return 0
                stmt = select(col(GameSession.id)).where(col(GameSession.id).in_(expired_ids))
                if db.get_bind().dialect.name == "postgresql":
                    stmt = stmt.with_for_update(skip_locked=True)
                locked_ids = list(db.exec(stmt).all())
                if not locked_ids:
                    return 0
                self._delete_dependents(db, locked_ids)
                db.exec(sa_delete(GameSession).where(col(GameSession.id).in_(locked_ids)))
                db.commit()
                return len(locked_ids)
        except SQLAlchemyError as exc:
            logger.warning("Falha ao limpar partidas expiradas (%s).", type(exc).__name__)
            return 0

    @staticmethod
    def lock_session(db: Session, session_id: str) -> GameSession | None:
        """Busca a partida travando a linha no Postgres (`FOR UPDATE`) antes de alterar."""
        stmt = select(GameSession).where(col(GameSession.id) == session_id)
        if db.get_bind().dialect.name == "postgresql":
            stmt = stmt.with_for_update()
        return db.exec(stmt).first()

    @staticmethod
    def as_utc(value: datetime) -> datetime:
        """Normaliza datetimes sem fuso (SQLite) ou com fuso (Postgres) para UTC."""
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)

    @staticmethod
    def _delete_dependents(db: Session, session_ids: list[str]) -> None:
        """Remove linhas de todas as tabelas do metadata que tenham a coluna `session_id`."""
        for table in reversed(metadata.sorted_tables):
            if "session_id" in table.c:
                db.exec(sa_delete(table).where(table.c.session_id.in_(session_ids)))

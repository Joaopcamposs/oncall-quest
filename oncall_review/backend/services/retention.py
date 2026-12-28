"""Exclusão manual de partidas e limpeza automática após 90 dias."""

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.exc import SQLAlchemyError

from oncall_review.backend.db.database import Database
from oncall_review.backend.db.tables import ReviewSessionRow
from oncall_review.backend.errors import SessionNotFoundError

RETENTION_DAYS = 90

logger = logging.getLogger("oncall_review.retention")


class RetentionService:
    """Apaga partidas sob demanda e remove registros vencidos sem expor identificadores em log."""

    def __init__(self, database: Database) -> None:
        """Recebe o acesso ao banco do módulo."""
        self.database = database

    def delete(self, session_id: str) -> None:
        """Apaga a partida indicada; no Postgres trava a linha antes de remover."""
        with self.database.session() as db:
            exists = db.execute(
                select(ReviewSessionRow.id)
                .where(ReviewSessionRow.id == session_id)
                .with_for_update()
            ).scalar_one_or_none()
            if exists is None:
                raise SessionNotFoundError("Partida não encontrada.")
            db.execute(delete(ReviewSessionRow).where(ReviewSessionRow.id == session_id))
            db.commit()

    def purge_expired(self, now: datetime | None = None) -> int:
        """Remove partidas com mais de 90 dias; erro de banco vai para o log e não propaga."""
        reference = self._normalize_utc(now if now is not None else datetime.now(UTC))
        cutoff = reference - timedelta(days=RETENTION_DAYS)
        # SQLite grava DateTime sem fuso; Postgres pode usar com ou sem fuso conforme a coluna.
        bound = cutoff.replace(tzinfo=None) if self.database.schema is None else cutoff
        try:
            with self.database.session() as db:
                deleted_ids = db.execute(
                    delete(ReviewSessionRow)
                    .where(ReviewSessionRow.created_at < bound)
                    .returning(ReviewSessionRow.id)
                ).scalars()
                count = len(deleted_ids.all())
                db.commit()
                return count
        except SQLAlchemyError:
            logger.exception("Falha ao limpar partidas vencidas.")
            return 0

    @staticmethod
    def _normalize_utc(value: datetime) -> datetime:
        """Converte o instante para UTC com fuso explícito."""
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)

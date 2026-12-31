"""Serviço de retenção e remoção de partidas do OnCall Arch."""

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.exc import SQLAlchemyError

from oncall_arch.backend.db.database import Database
from oncall_arch.backend.db.tables import (
    ArchRoundRehearsalRow,
    ArchRoundResultRow,
    ArchSessionRow,
)
from oncall_arch.backend.errors import NotFoundError

RETENTION_DAYS = 90

logger = logging.getLogger(__name__)


class RetentionService:
    """Apaga partidas sob demanda e remove partidas expiradas após o prazo de retenção."""

    def __init__(self, database: Database) -> None:
        """Recebe a instância do banco do módulo."""
        self.database = database

    @staticmethod
    def to_utc(value: datetime) -> datetime:
        """Normaliza um datetime (com ou sem fuso) para UTC."""
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)

    def _cutoff_param(self, now: datetime | None = None) -> datetime:
        """Calcula o instante de corte em UTC (exatamente 90 dias ainda fica)."""
        reference = self.to_utc(now if now is not None else datetime.now(UTC))
        cutoff = reference - timedelta(days=RETENTION_DAYS)
        if self.database.schema is None:
            return cutoff.replace(tzinfo=None)
        return cutoff

    def delete(self, session_id: str) -> None:
        """Apaga a partida e todas as linhas dependentes; levanta 404 se não existir."""
        with self.database.session() as db:
            stmt = select(ArchSessionRow).where(ArchSessionRow.id == session_id)
            if self.database.schema is not None:
                stmt = stmt.with_for_update()
            row = db.scalars(stmt).first()
            if row is None:
                raise NotFoundError("Partida não encontrada.")
            db.execute(
                delete(ArchRoundResultRow).where(ArchRoundResultRow.session_id == session_id)
            )
            db.execute(
                delete(ArchRoundRehearsalRow).where(ArchRoundRehearsalRow.session_id == session_id)
            )
            db.execute(delete(ArchSessionRow).where(ArchSessionRow.id == session_id))
            db.commit()

    def purge_expired(self, now: datetime | None = None) -> int:
        """Remove partidas iniciadas há mais de 90 dias; falha de banco é registrada e ignorada."""
        cutoff = self._cutoff_param(now)
        try:
            with self.database.session() as db:
                stmt = select(ArchSessionRow.id).where(ArchSessionRow.created_at < cutoff)
                if self.database.schema is not None:
                    stmt = stmt.with_for_update(skip_locked=True)
                expired_ids = list(db.scalars(stmt).all())
                if not expired_ids:
                    return 0
                db.execute(
                    delete(ArchRoundResultRow).where(ArchRoundResultRow.session_id.in_(expired_ids))
                )
                db.execute(
                    delete(ArchRoundRehearsalRow).where(
                        ArchRoundRehearsalRow.session_id.in_(expired_ids)
                    )
                )
                db.execute(delete(ArchSessionRow).where(ArchSessionRow.id.in_(expired_ids)))
                db.commit()
                return len(expired_ids)
        except SQLAlchemyError as exc:
            logger.warning(
                "Falha ao limpar partidas expiradas do oncall_arch (%s).",
                type(exc).__name__,
            )
            return 0

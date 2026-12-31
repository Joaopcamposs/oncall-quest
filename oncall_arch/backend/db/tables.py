"""Tabelas do OnCall Arch com `MetaData` próprio (sem compartilhar `SQLModel.metadata`)."""

from datetime import UTC, datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, MetaData, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# MetaData exclusivo do módulo: evita criar ou alterar tabelas de outros jogos no mesmo banco.
arch_metadata = MetaData()


def utc_now() -> datetime:
    """Instante atual em UTC usado como carimbo padrão das linhas."""
    return datetime.now(UTC)


class ArchBase(DeclarativeBase):
    """Base declarativa ligada exclusivamente ao `MetaData` do módulo."""

    metadata = arch_metadata


class ArchSessionRow(ArchBase):
    """Uma partida em andamento ou concluída."""

    __tablename__ = "arch_sessions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    scenario_id: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class ArchRoundResultRow(ArchBase):
    """Resultado persistido de uma rodada; a chave composta impede submissão duplicada."""

    __tablename__ = "arch_round_results"

    session_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("arch_sessions.id"), primary_key=True
    )
    round_number: Mapped[int] = mapped_column(Integer, primary_key=True)
    round_id: Mapped[str] = mapped_column(String(64), nullable=False)
    choices_json: Mapped[str] = mapped_column(Text, nullable=False)
    result_json: Mapped[str] = mapped_column(Text, nullable=False)
    tradeoff_json: Mapped[str] = mapped_column(Text, nullable=False)
    cash_balance_after: Mapped[float] = mapped_column(Float, nullable=False)
    locks_json: Mapped[str] = mapped_column(Text, nullable=False)
    commitments_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    expired_notices_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class ArchRoundRehearsalRow(ArchBase):
    """Único ensaio permitido por rodada; a chave composta garante uso único."""

    __tablename__ = "arch_round_rehearsals"

    session_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("arch_sessions.id"), primary_key=True
    )
    round_number: Mapped[int] = mapped_column(Integer, primary_key=True)
    choices_json: Mapped[str] = mapped_column(Text, nullable=False)
    rehearsal_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

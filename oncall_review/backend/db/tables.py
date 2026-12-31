"""Tabelas SQLAlchemy com `MetaData` próprio do módulo (isolado de `SQLModel.metadata`)."""

from datetime import UTC, datetime

from sqlalchemy import DateTime, Integer, MetaData, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# MetaData dedicado: garante que `create_all` nunca toque em tabelas de outros módulos.
metadata = MetaData()


def utc_now() -> datetime:
    """Instante atual em UTC para carimbos de criação e envio."""
    return datetime.now(UTC)


class ReviewBase(DeclarativeBase):
    """Base declarativa vinculada exclusivamente ao `metadata` do OnCall Review."""

    metadata = metadata


class ReviewSessionRow(ReviewBase):
    """Uma partida de revisão: nasce aberta e recebe resultado único no envio."""

    __tablename__ = "review_sessions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    scenario_id: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verdict: Mapped[str | None] = mapped_column(String(32), nullable=True)
    score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    grade: Mapped[str | None] = mapped_column(String(4), nullable=True)
    comments_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    result_json: Mapped[str | None] = mapped_column(Text, nullable=True)

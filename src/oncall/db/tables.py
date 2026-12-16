from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy.pool import StaticPool
from sqlmodel import Field, SQLModel, create_engine


def _now() -> datetime:
    return datetime.now(UTC)


class GameSession(SQLModel, table=True):
    id: str = Field(primary_key=True)
    scenario_id: str
    created_at: datetime = Field(default_factory=_now)


class OpenedArtifact(SQLModel, table=True):
    session_id: str = Field(primary_key=True, foreign_key="gamesession.id")
    artifact_id: str = Field(primary_key=True)
    opened_at: datetime = Field(default_factory=_now)


class StoredRoundResult(SQLModel, table=True):
    session_id: str = Field(primary_key=True, foreign_key="gamesession.id")
    round_id: str = Field(primary_key=True)
    answers_json: str
    result_json: str
    submitted_at: datetime = Field(default_factory=_now)


def make_engine(url: str):
    kwargs: dict = {}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
        if ":memory:" in url or url.rstrip("/") == "sqlite:":
            kwargs["poolclass"] = StaticPool
    engine = create_engine(url, **kwargs)
    SQLModel.metadata.create_all(engine)
    return engine

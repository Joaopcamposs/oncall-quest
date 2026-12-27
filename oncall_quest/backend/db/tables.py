"""Tabelas do SQLModel: nove tabelas, usadas direto pelo serviço (sem camada de repositório)."""

from datetime import UTC, datetime

from sqlmodel import Field, SQLModel

# Metadados com as tabelas abaixo; importar este módulo as registra (usado em `create_tables`).
metadata = SQLModel.metadata


def utc_now() -> datetime:
    """Instante atual em UTC, usado como valor padrão dos carimbos de data."""
    return datetime.now(UTC)


class GameSession(SQLModel, table=True):
    """Uma partida: um jogador percorrendo um cenário."""

    id: str = Field(primary_key=True)
    scenario_id: str
    stack: str = Field(default="python")
    created_at: datetime = Field(default_factory=utc_now)


class OpenedArtifact(SQLModel, table=True):
    """Artefato que o jogador abriu; alimenta os critérios de evidência."""

    session_id: str = Field(primary_key=True, foreign_key="gamesession.id")
    artifact_id: str = Field(primary_key=True)
    opened_at: datetime = Field(default_factory=utc_now)


class StoredRoundResult(SQLModel, table=True):
    """Resposta e resultado de uma rodada; a chave composta garante uma submissão por rodada."""

    session_id: str = Field(primary_key=True, foreign_key="gamesession.id")
    round_id: str = Field(primary_key=True)
    answers_json: str
    result_json: str
    submitted_at: datetime = Field(default_factory=utc_now)


class TurnLog(SQLModel, table=True):
    """Registro append-only de cada turno numa rodada em grafo; reconstrói o estado."""

    session_id: str = Field(primary_key=True, foreign_key="gamesession.id")
    round_id: str = Field(primary_key=True)
    seq: int = Field(primary_key=True)
    node_from: str
    action_id: str
    text: str | None = None
    node_to: str
    decided_by: str = Field(default="regex")
    probe_ids: str | None = None
    created_at: datetime = Field(default_factory=utc_now)


class SessionLlmKey(SQLModel, table=True):
    """Chave Gemini do jogador guardada cifrada por partida, com prazo curto."""

    session_id: str = Field(primary_key=True, foreign_key="gamesession.id")
    ciphertext: str
    masked: str
    expires_at: datetime


class SessionReport(SQLModel, table=True):
    """Relatório final da partida, gerado uma vez ao fechar a última rodada."""

    session_id: str = Field(primary_key=True, foreign_key="gamesession.id")
    report_json: str
    created_at: datetime = Field(default_factory=utc_now)


class RecordedStep(SQLModel, table=True):
    """Snapshot do que foi exibido ao jogador em cada turno respondido."""

    session_id: str = Field(primary_key=True, foreign_key="gamesession.id")
    round_id: str = Field(primary_key=True)
    seq: int = Field(primary_key=True)
    shown_json: str
    prompt: str
    answer: str = Field(default="")
    closing_json: str | None = None
    content_version: str
    created_at: datetime = Field(default_factory=utc_now)


class PracticeSession(SQLModel, table=True):
    """Marca partidas de treino restritas a uma única rodada do cenário."""

    session_id: str = Field(primary_key=True, foreign_key="gamesession.id")
    round_id: str


class SessionPlayer(SQLModel, table=True):
    """Nome opcional do jogador de uma partida; partida sem nome não tem linha."""

    session_id: str = Field(primary_key=True, foreign_key="gamesession.id")
    name: str

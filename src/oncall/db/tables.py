"""Tabelas do SQLModel: cinco tabelas, usadas direto pelo serviço (sem camada de repositório)."""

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
    llm_calls: int = Field(default=0)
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
    messages_json: str | None = None
    decided_by: str = Field(default="regex")
    created_at: datetime = Field(default_factory=utc_now)


class SessionLlmKey(SQLModel, table=True):
    """Chave Gemini do jogador guardada cifrada por partida, com prazo curto."""

    session_id: str = Field(primary_key=True, foreign_key="gamesession.id")
    ciphertext: str
    masked: str
    expires_at: datetime

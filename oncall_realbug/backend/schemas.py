"""Payloads da API do módulo."""

from typing import Self

from pydantic import BaseModel, Field, model_validator

from oncall_realbug.backend.domain.mission import Difficulty, Fix, Moment, Ports, Shortcut


class FieldError(BaseModel):
    """Campo recusado, sem repetir o valor enviado."""

    field: str
    message: str


class ErrorResponse(BaseModel):
    """Formato único de erro da API."""

    error: str
    details: list[FieldError] | None = None


class MissionSummary(BaseModel):
    """Missão na tela inicial."""

    id: str
    title: str
    summary: str
    difficulty: Difficulty
    minutes: tuple[int, int]


class MissionDetail(MissionSummary):
    """Tudo o que o jogador lê antes de começar."""

    story: str
    requirements: list[str]
    rules: list[str]
    recovered: list[str]
    ports: Ports
    apply_command: str
    # Nome do arquivo baixado e da pasta que sai dele.
    archive_name: str
    folder_name: str


class DebriefRequest(BaseModel):
    """Pedido da explicação: o código do verificador ou a desistência."""

    code: str | None = Field(default=None, min_length=1, max_length=40)
    give_up: bool = False

    @model_validator(mode="after")
    def exactly_one(self) -> Self:
        """Nem os dois, nem nenhum."""
        if (self.code is None) != self.give_up:
            raise ValueError("Envie o código de encerramento ou give_up=true, um dos dois.")
        return self


class DebriefOut(BaseModel):
    """A explicação de uma missão."""

    solved: bool
    explanation: str
    timeline: list[Moment]
    fixes: list[Fix]
    shortcuts: list[Shortcut]
    review: str

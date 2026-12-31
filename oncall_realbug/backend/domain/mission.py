"""Formato do conteúdo de uma missão, validado na subida da aplicação."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class Difficulty(StrEnum):
    """Quão longe o sintoma está da causa e quanto há para investigar."""

    MEDIUM = "media"
    HARD = "dificil"


class Content(BaseModel):
    """Base: campo desconhecido no YAML é erro de digitação, não informação extra."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class Ports(Content):
    """Portas padrão da missão no computador do jogador (faixa reservada ao jogo)."""

    central: int = Field(ge=18080, le=18099)
    api: int = Field(ge=18080, le=18099)


class Mission(Content):
    """O que o jogador pode ver antes de resolver (mission.yaml)."""

    id: str = Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")
    order: int
    title: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    difficulty: Difficulty
    minutes: tuple[int, int]
    story: str = Field(min_length=1)
    requirements: list[str] = Field(min_length=1)
    rules: list[str] = Field(min_length=1)
    recovered: list[str] = Field(min_length=1)
    ports: Ports
    apply_command: str
    # Lista de permitidos do pacote baixado, relativa a `missao/`.
    files: list[str] = Field(min_length=1)


class Moment(Content):
    """Um ponto da linha do tempo do incidente."""

    time: str
    text: str


class Fix(Content):
    """Uma correção legítima e o que ela custa."""

    title: str
    text: str
    tradeoff: str


class Shortcut(Content):
    """Uma saída que parece resolver e não resolve."""

    title: str
    text: str


class Debrief(Content):
    """A explicação (gabarito/gabarito.yaml): só sai depois do código ou da desistência."""

    code: str = Field(pattern=r"^[A-Z]{3}-[0-9A-F]{8}$")
    explanation: str = Field(min_length=1)
    timeline: list[Moment] = Field(min_length=1)
    fixes: list[Fix] = Field(min_length=2)
    shortcuts: list[Shortcut] = Field(min_length=1)
    review: str = Field(min_length=1)

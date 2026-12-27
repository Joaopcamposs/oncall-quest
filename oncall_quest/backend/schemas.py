"""Contratos da API (corpos de requisição e resposta); o formato vem de docs/CONTRACT.md."""

import unicodedata
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator
from pydantic_core import PydanticCustomError

from oncall_quest.backend.domain.scenario import (
    ActionKind,
    Artifact,
    ArtifactType,
    Character,
    CriterionKind,
    Difficulty,
    Ending,
    GlossaryItem,
    Question,
    Round,
    RoundMode,
    Scenario,
)


class Grade(StrEnum):
    """Nota de uma rodada ou da partida inteira."""

    S = "S"
    A = "A"
    B = "B"
    C = "C"


class HitSource(StrEnum):
    """Origem de um acerto ou penalidade aplicada na rubrica."""

    REGEX = "regex"
    LLM = "llm"


class JudgeStatus(StrEnum):
    """Estado da avaliação pelo juiz LLM ao fechar uma rodada."""

    OFF = "off"
    OK = "ok"
    FAILED = "failed"


class HealthResponse(BaseModel):
    """Estado do serviço."""

    status: str


class FieldError(BaseModel):
    """Um campo inválido da requisição; nunca carrega o valor enviado."""

    field: str = Field(description="Caminho do campo, ex.: `body.scenario_id`")
    message: str


class ErrorResponse(BaseModel):
    """Corpo padrão de erro, com mensagem segura. `details` só aparece em erros de validação."""

    error: str
    details: list[FieldError] | None = None


ERROR_DESCRIPTIONS: dict[int, str] = {
    403: "Rodada ainda não liberada.",
    404: "Cenário, sessão, rodada, artefato ou rota inexistente.",
    409: "Rodada já respondida ou operação incompatível com o modo da rodada.",
    422: (
        "Corpo inválido, pergunta ou ação desconhecida, resposta acima de `max_chars` "
        "ou limite de turnos excedido."
    ),
    502: "Falha ou indisponibilidade do Gemini ao validar a chave.",
    503: "Recurso de LLM indisponível neste servidor.",
}


class ApiDocs:
    """Helpers de documentação OpenAPI/Swagger para as rotas da API."""

    @staticmethod
    def error_responses(statuses: list[int]) -> dict[int | str, dict[str, Any]]:
        """Monta o `responses` do Swagger para os erros que a rota pode devolver."""
        return {
            status: {"model": ErrorResponse, "description": ERROR_DESCRIPTIONS[status]}
            for status in statuses
        }


class CriterionResult(BaseModel):
    """Como um critério da rubrica saiu numa rodada."""

    id: str
    label: str
    kind: CriterionKind
    points: float
    earned: float
    hit: bool
    partial: bool = False
    feedback: str
    source: HitSource | None = None
    quote: str | None = None


class RoundResult(BaseModel):
    """Resultado de uma rodada: nota, critérios e o que realmente aconteceu."""

    round_id: str
    score: float
    max: float
    grade: Grade
    ending: Ending | None = None
    judge: JudgeStatus = JudgeStatus.OFF
    criteria: list[CriterionResult]
    explanation: str
    next_narrative: str | None = None
    next_round_id: str | None = None


class StackSummary(BaseModel):
    """Stack disponível para seleção em um cenário."""

    id: str
    label: str


class ScenarioSummary(BaseModel):
    """Cenário na tela de seleção."""

    id: str
    title: str
    summary: str
    difficulty: Difficulty
    estimated_minutes: int
    tags: list[str]
    rounds_count: int
    stacks: list[StackSummary]

    @classmethod
    def from_scenario(cls, scenario: Scenario) -> ScenarioSummary:
        """Resume o cenário para a listagem."""
        meta = scenario.meta
        return cls(
            id=meta.id,
            title=meta.title,
            summary=meta.summary,
            difficulty=meta.difficulty,
            estimated_minutes=meta.estimated_minutes,
            tags=meta.tags,
            rounds_count=len(scenario.rounds),
            stacks=[StackSummary(id=s.id, label=s.label) for s in scenario.stacks],
        )


class RoundRef(BaseModel):
    """Referência a uma rodada na lista do cenário."""

    id: str
    order: int
    title: str


class ScenarioDetail(BaseModel):
    """Metadados completos do cenário, com glossário e a lista de rodadas."""

    id: str
    title: str
    summary: str
    difficulty: Difficulty
    estimated_minutes: int
    tags: list[str]
    characters: list[Character]
    glossary: list[GlossaryItem]
    stacks: list[StackSummary]
    rounds: list[RoundRef]

    @classmethod
    def from_scenario(cls, scenario: Scenario) -> ScenarioDetail:
        """Monta o detalhe a partir do cenário."""
        meta = scenario.meta
        return cls(
            id=meta.id,
            title=meta.title,
            summary=meta.summary,
            difficulty=meta.difficulty,
            estimated_minutes=meta.estimated_minutes,
            tags=meta.tags,
            characters=meta.characters,
            glossary=meta.glossary,
            stacks=[StackSummary(id=s.id, label=s.label) for s in scenario.stacks],
            rounds=[RoundRef(id=r.id, order=r.order, title=r.title) for r in scenario.rounds],
        )


class PublicArtifact(BaseModel):
    """Artefato como o jogador vê: sem `red_herring`."""

    id: str
    type: ArtifactType
    title: str
    language: str | None
    content: str

    @classmethod
    def from_artifact(cls, artifact: Artifact) -> PublicArtifact:
        """Copia só os campos públicos do artefato."""
        return cls(
            id=artifact.id,
            type=artifact.type,
            title=artifact.title,
            language=artifact.language,
            content=artifact.content,
        )


class PublicQuestion(BaseModel):
    """Pergunta como o jogador vê."""

    id: str
    prompt: str
    max_chars: int

    @classmethod
    def from_question(cls, question: Question) -> PublicQuestion:
        """Copia os campos públicos da pergunta."""
        return cls(id=question.id, prompt=question.prompt, max_chars=question.max_chars)


class PublicRound(BaseModel):
    """Rodada como o jogador vê: sem rubrica, sem `red_herring` e sem desfecho."""

    id: str
    order: int
    title: str
    clock: str
    mode: RoundMode
    narrative: str
    artifacts: list[PublicArtifact]
    questions: list[PublicQuestion]

    @classmethod
    def from_round(cls, round: Round, revealed_artifacts: set[str] | None = None) -> PublicRound:
        """Monta a visão pública; é aqui que o gabarito deixa de existir para a API."""
        artifacts = (
            [a for a in round.artifacts if a.id in revealed_artifacts]
            if round.mode == RoundMode.GRAPH and revealed_artifacts is not None
            else round.artifacts
        )
        questions = [] if round.mode == RoundMode.GRAPH else round.questions
        return cls(
            id=round.id,
            order=round.order,
            title=round.title,
            clock=round.clock,
            mode=round.mode,
            narrative=round.narrative,
            artifacts=[PublicArtifact.from_artifact(a) for a in artifacts],
            questions=[PublicQuestion.from_question(q) for q in questions],
        )


class TranscriptEntry(BaseModel):
    """Uma entrada na conversa de uma rodada em turnos."""

    model_config = ConfigDict(populate_by_name=True)

    seq: int
    kind: Literal["message", "player", "action"]
    sender: str = Field(alias="from")
    text: str


class PublicAction(BaseModel):
    """Ação disponível para o jogador no nó atual, sem rotas nem condições internas."""

    id: str
    kind: ActionKind
    label: str
    prompt: str | None = None
    max_chars: int | None = None


class TurnTimer(BaseModel):
    """Cronômetro opcional disparado no frontend ao entrar num nó com `timer_seconds`."""

    seconds: int
    nudge: str


class PublicProbe(BaseModel):
    """Pergunta extra do Rafael pendente antes do desfecho da rodada."""

    criterion_id: str
    question: str


class DecidedBy(StrEnum):
    """Origem da decisão de rota em um turno de grafo."""

    REGEX = "regex"
    DEFAULT = "default"
    PROBE = "probe"


class TurnState(BaseModel):
    """Estado atual reconstruído de uma rodada em grafo."""

    node_id: str
    clock: str
    transcript: list[TranscriptEntry]
    artifacts: list[PublicArtifact]
    actions: list[PublicAction]
    probe: PublicProbe | None = None
    timer: TurnTimer | None = None
    result: RoundResult | None = None


class TurnRequest(BaseModel):
    """Corpo para executar um turno numa rodada em grafo."""

    action_id: str
    text: str | None = None


class CreateSession(BaseModel):
    """Pedido para abrir uma partida."""

    scenario_id: str
    stack: str | None = None
    round_id: str | None = None
    player_name: str | None = None

    @field_validator("player_name")
    @classmethod
    def normalize_player_name(cls, value: str | None) -> str | None:
        """Normaliza espaços, converte vazio em `None` e barra controle ou > 40 caracteres."""
        if value is None:
            return None
        if any(unicodedata.category(ch) == "Cc" for ch in value):
            raise PydanticCustomError("player_name", "Nome contém caractere inválido.")
        normalized = " ".join(value.split())
        if not normalized:
            return None
        if len(normalized) > 40:
            raise PydanticCustomError("player_name", "Nome deve ter no máximo 40 caracteres.")
        return normalized


class SessionCreated(BaseModel):
    """Partida aberta, já apontando para a primeira rodada."""

    session_id: str
    current_round_id: str | None


class SessionState(BaseModel):
    """Andamento de uma partida."""

    scenario_id: str
    stack: str
    current_round_id: str | None
    completed_round_ids: list[str]
    total_score: float
    total_max: float
    practice_round_id: str | None = None
    player_name: str | None = None


class OpenedRef(BaseModel):
    """Referência curta a uma tela aberta durante um passo da gravação."""

    id: str
    title: str


class RecordedStepView(BaseModel):
    """Um passo respondido na gravação pública de uma rodada."""

    seq: int
    answered_at: str
    seconds: int
    shown: list[TranscriptEntry]
    prompt: str
    answer: str
    opened: list[OpenedRef]


class RecordedRoundView(BaseModel):
    """Gravação pública de uma rodada com ao menos uma resposta."""

    round_id: str
    title: str
    exact: bool
    steps: list[RecordedStepView]
    closing: list[TranscriptEntry]
    result: RoundResult | None = None


class SessionRecording(BaseModel):
    """Gravação pública completa de uma partida, sem dados internos do grafo."""

    session_id: str
    scenario_id: str
    stack: str
    created_at: str
    practice_round_id: str | None = None
    player_name: str | None = None
    rounds: list[RecordedRoundView]


class AnswersBody(BaseModel):
    """Respostas de uma rodada, por id de pergunta."""

    answers: dict[str, str]


class ReportSource(StrEnum):
    """Origem do relatório final da partida."""

    LLM = "llm"
    RULES = "rules"


class PlayerReport(BaseModel):
    """Relatório final de desempenho do jogador ao concluir a partida."""

    source: ReportSource
    headline: str
    strengths: list[str]
    gaps: list[str]
    conduct: list[str]
    study: list[str]


class Summary(BaseModel):
    """Resumo da partida: só as rodadas concluídas, na ordem do cenário."""

    scenario_id: str
    rounds: list[RoundResult]
    total_score: float
    total_max: float
    grade: Grade
    report: PlayerReport | None = None


class ConfigResponse(BaseModel):
    """Configuração pública do servidor exposta ao cliente."""

    llm_available: bool
    default_judge: bool = False


class LlmKeyBody(BaseModel):
    """Chave da API do Gemini enviada pelo jogador para a partida."""

    api_key: str = Field(min_length=1, max_length=200)


class LlmKeyStatus(BaseModel):
    """Estado da chave LLM na partida; nunca expõe a chave completa."""

    enabled: bool
    masked: str | None = None
    expires_at: str | None = None

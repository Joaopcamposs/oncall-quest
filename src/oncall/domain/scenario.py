"""Pydantic models for scenario content and API payloads (see docs/CONTRACT.md)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Character(_Strict):
    id: str
    name: str
    role: str


class GlossaryItem(_Strict):
    term: str
    definition: str


class ScenarioMeta(_Strict):
    id: str
    title: str
    summary: str
    difficulty: Literal["facil", "medio", "dificil"]
    estimated_minutes: int
    tags: list[str] = Field(default_factory=list)
    characters: list[Character] = Field(default_factory=list)
    glossary: list[GlossaryItem] = Field(default_factory=list)


ArtifactType = Literal[
    "dashboard", "code", "stacktrace", "log", "chat", "config", "diagram", "note"
]


class Artifact(_Strict):
    id: str
    type: ArtifactType
    title: str
    language: str | None = None
    content: str
    red_herring: bool = False


class Question(_Strict):
    id: str
    prompt: str
    max_chars: int = 1500


class Criterion(_Strict):
    id: str
    question_id: str | None = None  # "*" or None => all answers
    label: str
    kind: Literal["concept", "evidence", "penalty"]
    points: float
    match: list[list[str]] = Field(default_factory=list)
    requires_artifacts_opened: list[str] = Field(default_factory=list)
    feedback_hit: str = ""
    feedback_miss: str = ""


class Outcome(_Strict):
    explanation: str
    next_narrative: str | None = None


class GoldenAnswer(_Strict):
    label: Literal["good", "medium", "bad"]
    answers: dict[str, str]
    expected_hits: list[str] = Field(default_factory=list)
    expected_misses: list[str] = Field(default_factory=list)
    opened_artifacts: list[str] = Field(default_factory=list)


class Round(_Strict):
    id: str
    order: int
    title: str
    clock: str
    narrative: str
    artifacts: list[Artifact] = Field(default_factory=list)
    questions: list[Question]
    rubric: list[Criterion]
    outcome: Outcome
    golden_answers: list[GoldenAnswer] = Field(default_factory=list)

    @property
    def max_points(self) -> float:
        return sum(c.points for c in self.rubric if c.points > 0)


class Scenario(_Strict):
    meta: ScenarioMeta
    rounds: list[Round]

    @property
    def id(self) -> str:
        return self.meta.id


# ---------- API payloads ----------


class CriterionResult(BaseModel):
    id: str
    label: str
    kind: str
    points: float
    earned: float
    hit: bool
    feedback: str


class RoundResult(BaseModel):
    round_id: str
    score: float
    max: float
    grade: Literal["S", "A", "B", "C"]
    criteria: list[CriterionResult]
    explanation: str
    next_narrative: str | None = None
    next_round_id: str | None = None


class ScenarioSummary(BaseModel):
    id: str
    title: str
    summary: str
    difficulty: str
    estimated_minutes: int
    tags: list[str]
    rounds_count: int


class RoundRef(BaseModel):
    id: str
    order: int
    title: str


class ScenarioDetail(BaseModel):
    id: str
    title: str
    summary: str
    difficulty: str
    estimated_minutes: int
    tags: list[str]
    characters: list[Character]
    glossary: list[GlossaryItem]
    rounds: list[RoundRef]


class PublicArtifact(BaseModel):
    id: str
    type: str
    title: str
    language: str | None
    content: str


class PublicQuestion(BaseModel):
    id: str
    prompt: str
    max_chars: int


class PublicRound(BaseModel):
    id: str
    order: int
    title: str
    clock: str
    narrative: str
    artifacts: list[PublicArtifact]
    questions: list[PublicQuestion]


class CreateSession(BaseModel):
    scenario_id: str


class SessionCreated(BaseModel):
    session_id: str
    current_round_id: str | None


class SessionState(BaseModel):
    scenario_id: str
    current_round_id: str | None
    completed_round_ids: list[str]
    total_score: float
    total_max: float


class AnswersBody(BaseModel):
    answers: dict[str, str]


class Summary(BaseModel):
    scenario_id: str
    rounds: list[RoundResult]
    total_score: float
    total_max: float
    grade: Literal["S", "A", "B", "C"]

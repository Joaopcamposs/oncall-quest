"""Payloads Pydantic da API HTTP do OnCall Review."""

from datetime import datetime

from pydantic import BaseModel, Field

from oncall_review.backend.domain.categories import CategoryId
from oncall_review.backend.domain.scenario import (
    Difficulty,
    DiffLineKind,
    FileStatus,
    Grade,
    LineSide,
    Severity,
    Verdict,
)


class FieldError(BaseModel):
    """Campo recusado na validação, sem ecoar o valor enviado."""

    field: str
    message: str


class ErrorResponse(BaseModel):
    """Formato único de erro da API."""

    error: str
    details: list[FieldError] | None = None


class ScenarioSummaryResponse(BaseModel):
    """Resumo público de um PR na tela inicial (sem contagem nem tipos de problema)."""

    id: str
    title: str
    summary: str
    difficulty: Difficulty
    estimated_minutes: int
    additions: int
    deletions: int
    changed_files: int
    total_files: int
    pr_number: int
    author: str


class CategoryResponse(BaseModel):
    """Categoria fixa de revisão exibida ao marcar uma linha."""

    id: CategoryId
    label: str
    description: str


class GradeThresholdResponse(BaseModel):
    """Faixa mínima de nota para um conceito."""

    grade: Grade
    min_score: int


class ScoringRulesResponse(BaseModel):
    """Regras públicas de pontuação exibidas antes do envio."""

    total_issue_points: int
    wrong_category_factor: float
    false_positive_penalty: int
    duplicate_wrong_after_hit_penalty: int
    approve_with_severe_penalty: int
    min_score: int
    max_comments: int
    line_tolerance: int
    grades: list[GradeThresholdResponse]


class CategoriesResponse(BaseModel):
    """Resposta de `GET /review/api/categories`."""

    categories: list[CategoryResponse]
    scoring_rules: ScoringRulesResponse


class CreateSessionRequest(BaseModel):
    """Corpo de `POST /review/api/sessions`."""

    scenario_id: str = Field(min_length=1, max_length=128)


class CreateSessionResponse(BaseModel):
    """Corpo de resposta `201` de `POST /review/api/sessions`."""

    session_id: str


class ReviewCommentInput(BaseModel):
    """Marcação enviada pelo jogador em uma linha do diff."""

    file: str = Field(min_length=1, max_length=260)
    side: LineSide
    line: int = Field(ge=1)
    category: CategoryId
    note: str = Field(default="", max_length=1000)


class SubmitReviewRequest(BaseModel):
    """Corpo de `POST /review/api/sessions/{sid}/review`."""

    verdict: Verdict
    comments: list[ReviewCommentInput] = Field(default_factory=list, max_length=20)


class PrMetadataResponse(BaseModel):
    """Cabeçalho do pull request."""

    number: int
    author: str
    source_branch: str
    target_branch: str
    commits: int


class DiffLineResponse(BaseModel):
    """Linha de um hunk no diff unificado."""

    kind: DiffLineKind
    old_line: int | None
    new_line: int | None
    content: str


class DiffHunkResponse(BaseModel):
    """Trecho contínuo do diff unificado."""

    old_start: int
    old_count: int
    new_start: int
    new_count: int
    lines: list[DiffLineResponse]


class ScenarioFileResponse(BaseModel):
    """Arquivo do PR com diff estruturado e versão completa para leitura."""

    path: str
    language: str
    status: FileStatus
    additions: int
    deletions: int
    hunks: list[DiffHunkResponse]
    head_content: str


class LineRefResponse(BaseModel):
    """Referência a uma linha do diff."""

    file: str
    side: LineSide
    line: int


class IssueResultResponse(BaseModel):
    """Resultado detalhado de um problema do gabarito após o envio."""

    id: str
    title: str
    severity: Severity
    weight: int
    earned_points: int
    status: str
    accepted_categories: list[CategoryId]
    chosen_category: CategoryId | None
    primary_line: LineRefResponse
    matched_line: LineRefResponse | None
    accepted_lines: list[LineRefResponse]
    explanation: str
    production_impact: str
    fix: str


class CommentEvaluationResponse(BaseModel):
    """Avaliação individual de cada marcação feita pelo jogador."""

    file: str
    side: LineSide
    line: int
    category: CategoryId
    note: str
    line_content: str
    outcome: str
    points_delta: int
    issue_id: str | None
    issue_title: str | None
    accepted_categories: list[CategoryId]
    explanation: str


class ScoreBreakdownResponse(BaseModel):
    """Conta detalhada da pontuação final."""

    issues_earned: int
    false_positive_penalties: int
    duplicate_penalties: int
    verdict_penalty: int
    raw_score: int
    final_score: int
    approved_with_severe: bool


class ReviewResultResponse(BaseModel):
    """Resultado completo devolvido apenas após o envio da revisão."""

    verdict: Verdict
    score: int
    grade: Grade
    breakdown: ScoreBreakdownResponse
    issues: list[IssueResultResponse]
    comments: list[CommentEvaluationResponse]


class SessionDetailResponse(BaseModel):
    """Estado público da partida; `result` só é preenchido depois do envio."""

    session_id: str
    scenario_id: str
    title: str
    summary: str
    difficulty: Difficulty
    estimated_minutes: int
    pr: PrMetadataResponse
    description: str
    context: str
    additions: int
    deletions: int
    files: list[ScenarioFileResponse]
    created_at: datetime
    submitted_at: datetime | None
    result: ReviewResultResponse | None = None

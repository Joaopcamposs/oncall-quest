"""Orquestração das partidas: listagem de PRs, criação de sessão e envio único da revisão."""

import json
import uuid
from datetime import UTC, datetime

from sqlalchemy import select, update

from oncall_review.backend.db.database import Database
from oncall_review.backend.db.tables import ReviewSessionRow
from oncall_review.backend.domain.categories import CategoryCatalog
from oncall_review.backend.domain.scenario import FileStatus, Grade, Scenario
from oncall_review.backend.errors import (
    InvalidReviewError,
    ScenarioNotFoundError,
    SessionAlreadySubmittedError,
    SessionNotFoundError,
)
from oncall_review.backend.schemas import (
    CategoriesResponse,
    CategoryResponse,
    DiffHunkResponse,
    DiffLineResponse,
    GradeThresholdResponse,
    PrMetadataResponse,
    ReviewResultResponse,
    ScenarioFileResponse,
    ScenarioSummaryResponse,
    ScoringRulesResponse,
    SessionDetailResponse,
    SubmitReviewRequest,
)
from oncall_review.backend.services.retention import RetentionService
from oncall_review.backend.services.scorer import ReviewScorer


class ReviewGameService:
    """Serviço principal do OnCall Review; não mantém estado mutável em módulo."""

    def __init__(
        self,
        scenarios: list[Scenario],
        database: Database,
        scorer: ReviewScorer,
        retention: RetentionService | None = None,
    ) -> None:
        """Recebe cenários carregados, banco de dados, corretor e retenção."""
        self.scenarios = scenarios
        self.scenarios_by_id: dict[str, Scenario] = {item.id: item for item in scenarios}
        self.database = database
        self.scorer = scorer
        self.retention = retention or RetentionService(database)

    def list_scenarios(self) -> list[ScenarioSummaryResponse]:
        """Lista pública de PRs para a tela inicial, sem informação sobre problemas."""
        return [
            ScenarioSummaryResponse(
                id=scenario.id,
                title=scenario.title,
                summary=scenario.summary,
                difficulty=scenario.difficulty,
                estimated_minutes=scenario.estimated_minutes,
                additions=scenario.total_additions(),
                deletions=scenario.total_deletions(),
                changed_files=sum(
                    1 for file in scenario.files if file.status != FileStatus.UNCHANGED
                ),
                total_files=len(scenario.files),
                pr_number=scenario.pr.number,
                author=scenario.pr.author,
            )
            for scenario in self.scenarios
        ]

    def categories_payload(self) -> CategoriesResponse:
        """Categorias fixas e regras públicas da nota."""
        rules = CategoryCatalog.rules()
        return CategoriesResponse(
            categories=[
                CategoryResponse(id=item.id, label=item.label, description=item.description)
                for item in CategoryCatalog.all()
            ],
            scoring_rules=ScoringRulesResponse(
                total_issue_points=rules.total_issue_points,
                wrong_category_factor=rules.wrong_category_factor,
                false_positive_penalty=rules.false_positive_penalty,
                duplicate_wrong_after_hit_penalty=rules.duplicate_wrong_after_hit_penalty,
                approve_with_severe_penalty=rules.approve_with_severe_penalty,
                min_score=rules.min_score,
                max_comments=rules.max_comments,
                line_tolerance=rules.line_tolerance,
                grades=[
                    GradeThresholdResponse(grade=Grade(g.grade), min_score=g.min_score)
                    for g in rules.grades
                ],
            ),
        )

    def create_session(self, scenario_id: str) -> str:
        """Limpa partidas vencidas e abre uma nova partida para o PR escolhido."""
        if scenario_id not in self.scenarios_by_id:
            raise ScenarioNotFoundError("Pull request não encontrado.")

        self.retention.purge_expired()
        session_id = uuid.uuid7().hex
        now = datetime.now(UTC)
        with self.database.session() as db:
            db.add(ReviewSessionRow(id=session_id, scenario_id=scenario_id, created_at=now))
            db.commit()
        return session_id

    def get_session(self, session_id: str) -> SessionDetailResponse:
        """Devolve o PR completo da partida e o resultado apenas se já enviada."""
        with self.database.session() as db:
            row = db.get(ReviewSessionRow, session_id)
        if row is None:
            raise SessionNotFoundError("Partida não encontrada.")

        scenario = self.scenarios_by_id.get(row.scenario_id)
        if scenario is None:
            raise ScenarioNotFoundError("Pull request não encontrado.")

        result = (
            ReviewResultResponse.model_validate_json(row.result_json)
            if row.result_json is not None
            else None
        )
        return SessionDetailResponse(
            session_id=row.id,
            scenario_id=scenario.id,
            title=scenario.title,
            summary=scenario.summary,
            difficulty=scenario.difficulty,
            estimated_minutes=scenario.estimated_minutes,
            pr=PrMetadataResponse(
                number=scenario.pr.number,
                author=scenario.pr.author,
                source_branch=scenario.pr.source_branch,
                target_branch=scenario.pr.target_branch,
                commits=scenario.pr.commits,
            ),
            description=scenario.description,
            context=scenario.context,
            additions=scenario.total_additions(),
            deletions=scenario.total_deletions(),
            files=[
                ScenarioFileResponse(
                    path=file.path,
                    language=file.language,
                    status=file.status,
                    additions=file.additions,
                    deletions=file.deletions,
                    hunks=[
                        DiffHunkResponse(
                            old_start=hunk.old_start,
                            old_count=hunk.old_count,
                            new_start=hunk.new_start,
                            new_count=hunk.new_count,
                            lines=[
                                DiffLineResponse(
                                    kind=line.kind,
                                    old_line=line.old_line,
                                    new_line=line.new_line,
                                    content=line.content,
                                )
                                for line in hunk.lines
                            ],
                        )
                        for hunk in file.hunks
                    ],
                    head_content=file.head_content,
                )
                for file in sorted(
                    scenario.files,
                    key=lambda item: (item.status == FileStatus.UNCHANGED,),
                )
            ],
            created_at=row.created_at,
            submitted_at=row.submitted_at,
            result=result,
        )

    def submit_review(self, session_id: str, payload: SubmitReviewRequest) -> ReviewResultResponse:
        """Valida, corrige e grava o resultado de forma atômica (uma única submissão)."""
        rules = CategoryCatalog.rules()
        if len(payload.comments) > rules.max_comments:
            raise InvalidReviewError(f"A revisão aceita no máximo {rules.max_comments} marcações.")

        with self.database.session() as db:
            row = db.execute(
                select(ReviewSessionRow).where(ReviewSessionRow.id == session_id).with_for_update()
            ).scalar_one_or_none()
            if row is None:
                raise SessionNotFoundError("Partida não encontrada.")
            if row.submitted_at is not None:
                raise SessionAlreadySubmittedError("Esta partida já teve a revisão enviada.")

            scenario = self.scenarios_by_id.get(row.scenario_id)
            if scenario is None:
                raise ScenarioNotFoundError("Pull request não encontrado.")

            self._validate_comments(scenario, payload)
            result = self.scorer.score(scenario, payload.verdict, payload.comments)
            now = datetime.now(UTC)

            stmt = (
                update(ReviewSessionRow)
                .where(
                    ReviewSessionRow.id == session_id,
                    ReviewSessionRow.submitted_at.is_(None),
                )
                .values(
                    submitted_at=now,
                    verdict=payload.verdict.value,
                    score=result.score,
                    grade=result.grade.value,
                    comments_json=json.dumps(
                        [item.model_dump(mode="json") for item in payload.comments],
                        ensure_ascii=False,
                    ),
                    result_json=result.model_dump_json(),
                )
                .returning(ReviewSessionRow.id)
            )
            if db.execute(stmt).scalar_one_or_none() is None:
                still_exists = db.execute(
                    select(ReviewSessionRow.id).where(ReviewSessionRow.id == session_id)
                ).scalar_one_or_none()
                db.rollback()
                if still_exists is None:
                    raise SessionNotFoundError("Partida não encontrada.")
                raise SessionAlreadySubmittedError("Esta partida já teve a revisão enviada.")
            db.commit()
            return result

    @staticmethod
    def _validate_comments(scenario: Scenario, payload: SubmitReviewRequest) -> None:
        """Garante que toda marcação está no diff e que não há duas na mesma linha."""
        commentable = scenario.commentable_refs()
        seen: set[tuple[str, str, int]] = set()
        for comment in payload.comments:
            ref_key = (comment.file, comment.side, comment.line)
            if ref_key not in commentable:
                raise InvalidReviewError("Há uma marcação em linha fora do diff.")
            dup_key = (comment.file, comment.side.value, comment.line)
            if dup_key in seen:
                raise InvalidReviewError("Há mais de uma marcação na mesma linha.")
            seen.add(dup_key)

"""Correção determinística da revisão contra o gabarito do cenário."""

from collections import defaultdict
from dataclasses import dataclass

from oncall_review.backend.domain.categories import CategoryCatalog, CategoryId, ScoringRules
from oncall_review.backend.domain.scenario import (
    Grade,
    IssueKey,
    LineSide,
    MinorNote,
    Scenario,
    Severity,
    SuspiciousCorrectLine,
    Verdict,
)
from oncall_review.backend.schemas import (
    CommentEvaluationResponse,
    IssueResultResponse,
    LineRefResponse,
    ReviewCommentInput,
    ReviewResultResponse,
    ScoreBreakdownResponse,
)

GENERIC_FALSE_POSITIVE_REASON = (
    "Esta linha não apresenta problema relevante com as garantias e o contexto informados."
)


@dataclass(frozen=True, slots=True)
class _IssueEvaluation:
    """Resultado intermediário da avaliação de um problema do gabarito."""

    response: IssueResultResponse
    earned_points: int


class ReviewScorer:
    """Calcula nota, conceito e explicações segundo a tabela de `docs/DESIGN.md`."""

    def __init__(self, rules: ScoringRules | None = None) -> None:
        """Guarda as regras de pontuação (usa as regras padrão quando omitido)."""
        self.rules = rules or CategoryCatalog.rules()

    def grade_for(self, score: int) -> Grade:
        """Converte a pontuação inteira (0..100) no conceito S, A, B ou C."""
        for threshold in self.rules.grades:
            if score >= threshold.min_score:
                return Grade(threshold.grade)
        return Grade.C

    def score(
        self, scenario: Scenario, verdict: Verdict, comments: list[ReviewCommentInput]
    ) -> ReviewResultResponse:
        """Avalia cada problema e cada marcação (com tolerância de linha para acerto)."""
        answer_key = scenario.answer_key
        issue_by_line: dict[tuple[str, LineSide, int], IssueKey] = {}
        for issue in answer_key.issues:
            for ref in issue.accepted_lines:
                issue_by_line[ref.key()] = issue

        suspicious_by_line: dict[tuple[str, LineSide, int], SuspiciousCorrectLine] = {
            item.line.key(): item for item in answer_key.suspicious_correct
        }
        minor_by_line: dict[tuple[str, LineSide, int], MinorNote] = {}
        for note in answer_key.minor_notes:
            for ref in note.lines:
                minor_by_line[ref.key()] = note

        # Três passagens independentes da ordem das marcações:
        # 1) Acerto exato (linha aceita de A com categoria aceita por A).
        # 2) Tolerância ±N linhas para categoria aceita (inclui linha de outro problema A que não
        #    aceita a categoria, e observações menores; nunca linhas corretas suspeitas).
        # 3) Linha exata de A com categoria não aceita por A nem por qualquer vizinho (metade de A).
        comments_by_issue: dict[str, list[int]] = defaultdict(list)
        assigned: set[int] = set()
        pass1_hit_issues: set[str] = set()
        for idx, comment in enumerate(comments):
            key = (comment.file, comment.side, comment.line)
            exact_issue = issue_by_line.get(key)
            if exact_issue is not None and comment.category in exact_issue.accepted_categories:
                comments_by_issue[exact_issue.id].append(idx)
                assigned.add(idx)
                pass1_hit_issues.add(exact_issue.id)

        diff_positions = self._build_diff_positions(scenario)
        for idx, comment in enumerate(comments):
            if idx in assigned:
                continue
            key = (comment.file, comment.side, comment.line)
            if key in suspicious_by_line:
                continue
            nearby_issue = self._nearest_issue_for_category(
                comment, answer_key.issues, diff_positions, pass1_hit_issues
            )
            if nearby_issue is not None:
                comments_by_issue[nearby_issue.id].append(idx)
                assigned.add(idx)

        for idx, comment in enumerate(comments):
            if idx in assigned:
                continue
            key = (comment.file, comment.side, comment.line)
            if key in issue_by_line:
                comments_by_issue[issue_by_line[key].id].append(idx)
                assigned.add(idx)

        evaluations: dict[int, CommentEvaluationResponse] = {}
        issue_results: list[IssueResultResponse] = []
        issues_earned = 0
        duplicate_penalties = 0

        for issue in answer_key.issues:
            indices = comments_by_issue.get(issue.id, [])
            issue_eval, comment_evals, dup_penalty = self._evaluate_issue(
                scenario, issue, indices, comments
            )
            issue_results.append(issue_eval.response)
            issues_earned += issue_eval.earned_points
            duplicate_penalties += dup_penalty
            evaluations.update(comment_evals)

        missed_issues = [
            issue for issue in answer_key.issues if not comments_by_issue.get(issue.id)
        ]
        false_positive_penalties = 0
        for idx, comment in enumerate(comments):
            if idx in evaluations:
                continue
            key = (comment.file, comment.side, comment.line)
            line_content = scenario.content_for_side(comment.file, comment.side, comment.line)
            if key in minor_by_line:
                minor = minor_by_line[key]
                evaluations[idx] = CommentEvaluationResponse(
                    file=comment.file,
                    side=comment.side,
                    line=comment.line,
                    category=comment.category,
                    note=comment.note,
                    line_content=line_content,
                    outcome="minor_note",
                    points_delta=0,
                    issue_id=None,
                    issue_title=None,
                    accepted_categories=[],
                    explanation=minor.reason,
                )
            else:
                suspicious = suspicious_by_line.get(key)
                reason = suspicious.reason if suspicious else GENERIC_FALSE_POSITIVE_REASON
                near_line = self._nearest_missed_line(comment, missed_issues)
                if near_line is not None:
                    reason = f"{reason.rstrip()} Perto: o problema está na linha {near_line}."
                false_positive_penalties -= self.rules.false_positive_penalty
                evaluations[idx] = CommentEvaluationResponse(
                    file=comment.file,
                    side=comment.side,
                    line=comment.line,
                    category=comment.category,
                    note=comment.note,
                    line_content=line_content,
                    outcome="false_positive",
                    points_delta=-self.rules.false_positive_penalty,
                    issue_id=None,
                    issue_title=None,
                    accepted_categories=[],
                    explanation=reason,
                )

        has_severe = any(issue.severity == Severity.HIGH for issue in answer_key.issues)
        approved_with_severe = verdict == Verdict.APPROVE and has_severe
        verdict_penalty = -self.rules.approve_with_severe_penalty if approved_with_severe else 0

        raw_score = issues_earned + false_positive_penalties + duplicate_penalties + verdict_penalty
        final_score = max(self.rules.min_score, raw_score)
        grade = self.grade_for(final_score)

        ordered_comments = [evaluations[idx] for idx in range(len(comments))]
        return ReviewResultResponse(
            verdict=verdict,
            score=final_score,
            grade=grade,
            breakdown=ScoreBreakdownResponse(
                issues_earned=issues_earned,
                false_positive_penalties=false_positive_penalties,
                duplicate_penalties=duplicate_penalties,
                verdict_penalty=verdict_penalty,
                raw_score=raw_score,
                final_score=final_score,
                approved_with_severe=approved_with_severe,
            ),
            issues=issue_results,
            comments=ordered_comments,
        )

    @staticmethod
    def _nearest_missed_line(
        comment: ReviewCommentInput, missed_issues: list[IssueKey], max_distance: int = 15
    ) -> int | None:
        """Retorna a linha mais próxima de um problema não achado no mesmo arquivo e categoria."""
        best_line: int | None = None
        best_key: tuple[int, int, str] | None = None
        for issue in missed_issues:
            if comment.category not in issue.accepted_categories:
                continue
            for ref in issue.accepted_lines:
                if ref.file != comment.file or ref.side != comment.side:
                    continue
                dist = abs(ref.line - comment.line)
                if dist <= max_distance:
                    rank = (dist, ref.line, issue.id)
                    if best_key is None or rank < best_key:
                        best_key = rank
                        best_line = ref.line
        return best_line

    @staticmethod
    def _build_diff_positions(
        scenario: Scenario,
    ) -> dict[tuple[str, LineSide, int], tuple[int, int]]:
        """Mapeia cada linha do diff para `(indice_do_hunk, posicao_no_hunk)`."""
        positions: dict[tuple[str, LineSide, int], tuple[int, int]] = {}
        for file in scenario.files:
            for hunk_idx, hunk in enumerate(file.hunks):
                for line_idx, diff_line in enumerate(hunk.lines):
                    ref = diff_line.comment_ref(file.path)
                    positions[ref.key()] = (hunk_idx, line_idx)
        return positions

    def _nearest_issue_for_category(
        self,
        comment: ReviewCommentInput,
        issues: tuple[IssueKey, ...],
        diff_positions: dict[tuple[str, LineSide, int], tuple[int, int]],
        pass1_hit_issues: set[str],
    ) -> IssueKey | None:
        """Acha o problema vizinho mais próximo (≤ tolerância) compatível com a categoria."""
        comment_pos = diff_positions.get((comment.file, comment.side, comment.line))
        if comment_pos is None:
            return None

        best_issue: IssueKey | None = None
        best_rank: tuple[int, int, int, str] | None = None

        for issue in issues:
            if comment.category not in issue.accepted_categories:
                continue
            issue_min_dist: int | None = None
            for ref in issue.accepted_lines:
                if ref.file != comment.file:
                    continue
                target_pos = diff_positions.get(ref.key())
                if target_pos is None or target_pos[0] != comment_pos[0]:
                    continue
                dist = abs(target_pos[1] - comment_pos[1])
                if 1 <= dist <= self.rules.line_tolerance and (
                    issue_min_dist is None or dist < issue_min_dist
                ):
                    issue_min_dist = dist
            if issue_min_dist is None:
                continue
            # Ordem totalmente determinística e independente da ordem das marcações.
            rank = (
                issue_min_dist,
                1 if issue.id in pass1_hit_issues else 0,
                -issue.weight,
                issue.id,
            )
            if best_rank is None or rank < best_rank:
                best_rank = rank
                best_issue = issue

        return best_issue

    def _evaluate_issue(
        self,
        scenario: Scenario,
        issue: IssueKey,
        indices: list[int],
        comments: list[ReviewCommentInput],
    ) -> tuple[_IssueEvaluation, dict[int, CommentEvaluationResponse], int]:
        """Pontua um problema e classifica todas as marcações ligadas a ele."""
        accepted_set = set(issue.accepted_categories)
        comment_evals: dict[int, CommentEvaluationResponse] = {}
        duplicate_penalty = 0

        if not indices:
            response = IssueResultResponse(
                id=issue.id,
                title=issue.title,
                severity=issue.severity,
                weight=issue.weight,
                earned_points=0,
                status="missed",
                accepted_categories=list(issue.accepted_categories),
                chosen_category=None,
                primary_line=LineRefResponse(
                    file=issue.primary_line.file,
                    side=issue.primary_line.side,
                    line=issue.primary_line.line,
                ),
                matched_line=None,
                accepted_lines=[
                    LineRefResponse(file=ref.file, side=ref.side, line=ref.line)
                    for ref in issue.accepted_lines
                ],
                explanation=issue.explanation,
                production_impact=issue.production_impact,
                fix=issue.fix,
            )
            return _IssueEvaluation(response=response, earned_points=0), comment_evals, 0

        exact_keys = {ref.key() for ref in issue.accepted_lines}
        ordered_indices = sorted(
            indices,
            key=lambda i: (
                0 if (comments[i].file, comments[i].side, comments[i].line) in exact_keys else 1,
                comments[i].file,
                comments[i].side.value,
                comments[i].line,
                comments[i].category.value,
            ),
        )
        first_accepted = next(
            (idx for idx in ordered_indices if comments[idx].category in accepted_set), None
        )
        if first_accepted is not None:
            winner_idx = first_accepted
            earned = issue.weight
            status = "hit"
            has_accepted_hit = True
        else:
            winner_idx = ordered_indices[0]
            earned = int(issue.weight * self.rules.wrong_category_factor)
            status = "wrong_category"
            has_accepted_hit = False

        winner_comment = comments[winner_idx]
        for idx in ordered_indices:
            comment = comments[idx]
            line_content = scenario.content_for_side(comment.file, comment.side, comment.line)
            if idx == winner_idx:
                outcome = "hit" if has_accepted_hit else "wrong_category"
                delta = earned
                explanation = (
                    issue.explanation
                    if has_accepted_hit
                    else (
                        "Você achou a linha certa, mas a categoria não corresponde ao problema. "
                        f"Metade dos pontos ({earned} de {issue.weight})."
                    )
                )
            elif comment.category in accepted_set:
                outcome = "duplicate_accepted"
                delta = 0
                explanation = (
                    f"Esta marcação também aponta para '{issue.title}', já pontuado em outra linha."
                )
            elif has_accepted_hit:
                outcome = "duplicate_wrong_penalty"
                delta = -self.rules.duplicate_wrong_after_hit_penalty
                duplicate_penalty += delta
                explanation = (
                    f"Marcação repetida de '{issue.title}' com categoria errada após outra "
                    "marcação já ter acertado este problema."
                )
            else:
                outcome = "duplicate_accepted"
                delta = 0
                explanation = (
                    f"Esta marcação também aponta para '{issue.title}', já contabilizado em "
                    "outra linha com metade dos pontos."
                )

            comment_evals[idx] = CommentEvaluationResponse(
                file=comment.file,
                side=comment.side,
                line=comment.line,
                category=comment.category,
                note=comment.note,
                line_content=line_content,
                outcome=outcome,
                points_delta=delta,
                issue_id=issue.id,
                issue_title=issue.title,
                accepted_categories=list(issue.accepted_categories),
                explanation=explanation,
            )

        response = IssueResultResponse(
            id=issue.id,
            title=issue.title,
            severity=issue.severity,
            weight=issue.weight,
            earned_points=earned,
            status=status,
            accepted_categories=list(issue.accepted_categories),
            chosen_category=CategoryId(winner_comment.category),
            primary_line=LineRefResponse(
                file=issue.primary_line.file,
                side=issue.primary_line.side,
                line=issue.primary_line.line,
            ),
            matched_line=LineRefResponse(
                file=winner_comment.file, side=winner_comment.side, line=winner_comment.line
            ),
            accepted_lines=[
                LineRefResponse(file=ref.file, side=ref.side, line=ref.line)
                for ref in issue.accepted_lines
            ],
            explanation=issue.explanation,
            production_impact=issue.production_impact,
            fix=issue.fix,
        )
        return (
            _IssueEvaluation(response=response, earned_points=earned),
            comment_evals,
            duplicate_penalty,
        )

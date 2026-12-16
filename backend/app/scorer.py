"""Deterministic rubric scorer (no network, no LLM)."""

from __future__ import annotations

import re
import unicodedata
from typing import Protocol

from app.models import Criterion, CriterionResult, Round, RoundResult


def normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", stripped.lower()).strip()


def is_regex(pattern: str) -> bool:
    return len(pattern) >= 2 and pattern.startswith("/") and pattern.endswith("/")


def alternative_matches(alt: str, text: str) -> bool:
    if is_regex(alt):
        return re.search(alt[1:-1], text) is not None
    return normalize(alt) in text


def match_groups(groups: list[list[str]], text: str) -> bool:
    """AND across groups, OR within each group. No groups => no match."""
    if not groups:
        return False
    return all(any(alternative_matches(alt, text) for alt in group) for group in groups)


def grade_for(score: float, max_points: float) -> str:
    if max_points <= 0:
        return "C"
    pct = max(score, 0) / max_points
    if pct >= 0.90:
        return "S"
    if pct >= 0.75:
        return "A"
    if pct >= 0.55:
        return "B"
    return "C"


class Scorer(Protocol):
    def score(
        self, round: Round, answers: dict[str, str], opened_artifacts: set[str]
    ) -> RoundResult: ...


class RubricScorer:
    def score(
        self, round: Round, answers: dict[str, str], opened_artifacts: set[str]
    ) -> RoundResult:
        normalized = {qid: normalize(text) for qid, text in answers.items()}
        everything = " ".join(normalized.values())
        results: list[CriterionResult] = []
        total = 0.0
        for c in round.rubric:
            hit = self._hit(c, normalized, everything, opened_artifacts)
            earned = c.points if hit else 0.0
            total += earned
            results.append(
                CriterionResult(
                    id=c.id,
                    label=c.label,
                    kind=c.kind,
                    points=c.points,
                    earned=earned,
                    hit=hit,
                    feedback=c.feedback_hit if hit else c.feedback_miss,
                )
            )
        score = max(total, 0.0)
        max_points = round.max_points
        return RoundResult(
            round_id=round.id,
            score=score,
            max=max_points,
            grade=grade_for(score, max_points),
            criteria=results,
            explanation=round.outcome.explanation,
            next_narrative=round.outcome.next_narrative,
        )

    @staticmethod
    def _hit(c: Criterion, normalized: dict[str, str], everything: str, opened: set[str]) -> bool:
        if c.kind == "evidence":
            return bool(c.requires_artifacts_opened) and all(
                a in opened for a in c.requires_artifacts_opened
            )
        if c.question_id in (None, "*"):
            text = everything
        else:
            text = normalized.get(c.question_id, "")
        return match_groups(c.match, text)

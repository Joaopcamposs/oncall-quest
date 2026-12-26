"""Testes parametrizados de frases naturais (hit/miss) nos critérios concept."""

from pathlib import Path

import pytest
import yaml

from oncall_quest.backend.domain.scenario import Criterion, CriterionKind, Scenario
from oncall_quest.backend.services.scenario_loader import ScenarioLoader
from oncall_quest.backend.services.scorer import TextMatcher

ROOT = Path(__file__).resolve().parents[1]
SCENARIOS_DIR = ROOT / "scenarios"
PHRASES_PATH = Path(__file__).parent / "fixtures" / "criteria_phrases.yaml"


def _load_python_scenario() -> Scenario:
    """Carrega o cenário real `natal-2026` na stack Python."""
    return ScenarioLoader(SCENARIOS_DIR).load_stacks("natal-2026")["python"]


def _load_phrases() -> dict[str, dict[str, dict[str, list[str]]]]:
    """Lê a fixture de frases de teste por rodada e critério."""
    return yaml.safe_load(PHRASES_PATH.read_text(encoding="utf-8"))


def _concept_criteria(scenario: Scenario) -> dict[tuple[str, str], Criterion]:
    """Mapeia `(round_id, criterion_id)` para cada critério `concept` das rodadas."""
    return {
        (rnd.id, crit.id): crit
        for rnd in scenario.rounds
        for crit in rnd.rubric
        if crit.kind == CriterionKind.CONCEPT
    }


def _phrase_cases(kind: str) -> list[object]:
    """Monta os casos parametrizados de `hit` ou `miss` com o critério correspondente."""
    scenario = _load_python_scenario()
    criteria = _concept_criteria(scenario)
    phrases = _load_phrases()
    cases: list[object] = []
    for round_id, round_phrases in phrases.items():
        for criterion_id, entries in round_phrases.items():
            criterion = criteria[(round_id, criterion_id)]
            for idx, phrase in enumerate(entries[kind]):
                cases.append(
                    pytest.param(
                        criterion,
                        scenario.stack.terms,
                        phrase,
                        id=f"{round_id}-{criterion_id}-{kind}-{idx}",
                    )
                )
    return cases


def test_concept_criteria_have_phrases():
    """Todo critério concept das 6 rodadas tem ao menos 2 hits e 1 miss."""
    scenario = _load_python_scenario()
    phrases = _load_phrases()
    criteria = _concept_criteria(scenario)

    for round_id, criterion_id in criteria:
        assert round_id in phrases, f"rodada ausente na fixture: {round_id}"
        assert criterion_id in phrases[round_id], (
            f"critério ausente na fixture: {round_id}.{criterion_id}"
        )
        entry = phrases[round_id][criterion_id]
        assert len(entry.get("hit", [])) >= 2, (
            f"{round_id}.{criterion_id} precisa de pelo menos 2 frases hit"
        )
        assert len(entry.get("miss", [])) >= 1, (
            f"{round_id}.{criterion_id} precisa de pelo menos 1 frase miss"
        )


@pytest.mark.parametrize(("criterion", "terms", "phrase"), _phrase_cases("hit"))
def test_phrase_hits(criterion: Criterion, terms: list, phrase: str):
    """Frases naturais corretas devem pontuar após normalizar e canonicalizar."""
    text = TextMatcher.canonicalize(TextMatcher.normalize(phrase), terms)
    assert TextMatcher.match_criterion(criterion, text), (
        f"{criterion.id} não casou com hit: {phrase!r}"
    )


@pytest.mark.parametrize(("criterion", "terms", "phrase"), _phrase_cases("miss"))
def test_phrase_misses(criterion: Criterion, terms: list, phrase: str):
    """Negações e perguntas do mesmo tema não devem pontuar."""
    text = TextMatcher.canonicalize(TextMatcher.normalize(phrase), terms)
    assert not TextMatcher.match_criterion(criterion, text), (
        f"{criterion.id} casou indevidamente com miss: {phrase!r}"
    )

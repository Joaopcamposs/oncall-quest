"""Runs golden_answers of every scenario in scenarios/ (plus the test fixture)."""

from pathlib import Path

import pytest

from oncall.services.scenario_loader import ScenarioLoader
from oncall.services.scorer import RubricScorer

ROOT = Path(__file__).resolve().parents[1]
SOURCES = [ROOT / "scenarios", Path(__file__).parent / "fixtures"]

CASES = [
    pytest.param(sc, rnd, g, id=f"{sc.id}-{rnd.id}-{g.label}")
    for src in SOURCES
    for sc in ScenarioLoader(src).load_all().values()
    for rnd in sc.rounds
    for g in rnd.golden_answers
]


@pytest.mark.parametrize("scenario,rnd,golden", CASES)
def test_golden_answers(scenario, rnd, golden):
    result = RubricScorer().score(rnd, golden.answers, set(golden.opened_artifacts))
    hit = {c.id for c in result.criteria if c.hit}
    assert set(golden.expected_hits) <= hit, f"faltou acertar: {set(golden.expected_hits) - hit}"
    assert not (set(golden.expected_misses) & hit), (
        f"não deveria acertar: {set(golden.expected_misses) & hit}"
    )

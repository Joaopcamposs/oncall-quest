"""Respostas reais de partidas às cegas: o jogo precisa reconhecer o que o jogador disse.

Cada arquivo de `fixtures/playtest/` é uma rodada, com dois tipos de caso:
`routes` (para onde a resposta leva, a partir de um nó) e `scores` (critérios que o conjunto de
respostas de um jogador acerta ou não).
"""

from pathlib import Path

import pytest
import yaml

from oncall_quest.backend.domain.scenario import Round, Scenario
from oncall_quest.backend.services.graph import GraphNavigator
from oncall_quest.backend.services.scenario_loader import ScenarioLoader
from oncall_quest.backend.services.scorer import RubricScorer

SCENARIOS_DIR = Path(__file__).resolve().parents[1] / "scenarios"
FIXTURES_DIR = Path(__file__).parent / "fixtures" / "playtest"

SCENARIO: Scenario = ScenarioLoader(SCENARIOS_DIR).load_stacks("natal-2026")["python"]
ROUNDS: dict[str, Round] = {round_.id: round_ for round_ in SCENARIO.rounds}


def _cases(section: str) -> list[object]:
    """Casos de uma seção em todas as rodadas, com um id legível."""
    return [
        pytest.param(path.stem, case, id=f"{path.stem}-{index}-{case['who']}")
        for path in sorted(FIXTURES_DIR.glob("r*.yaml"))
        for index, case in enumerate(yaml.safe_load(path.read_text("utf-8")).get(section) or [])
    ]


@pytest.mark.parametrize(("round_id", "case"), _cases("routes"))
def test_real_answer_takes_the_right_route(round_id: str, case: dict):
    """A resposta leva a um nó aceito e nunca a um nó proibido."""
    round_ = ROUNDS[round_id]
    opened = {artifact.id for artifact in round_.artifacts}
    for node_id in case["from"]:
        node = next(n for n in round_.nodes if n.id == node_id)
        action = next(a for a in node.actions if a.id == case["action"].get(node_id))
        target = GraphNavigator.next_node_id(
            node, action, case["text"], opened, {node_id}, SCENARIO.stack.terms
        )
        assert target in case.get("to", [target]), f"{node_id} -> {target}: {case['text']!r}"
        assert target not in case.get("not_to", []), f"{node_id} -> {target}: {case['text']!r}"


@pytest.mark.parametrize(("round_id", "case"), _cases("scores"))
def test_real_answers_score_what_they_say(round_id: str, case: dict):
    """Os critérios ditos pelo jogador pontuam; os que ele não disse, não."""
    round_ = ROUNDS[round_id]
    ending = next(n for n in round_.nodes if n.ending is not None)
    replies = [(action_id, text) for action_id, text in case["replies"]]
    result = RubricScorer().score_graph(round_, replies, set(), set(), ending, SCENARIO.stack.terms)
    hit = {criterion.id for criterion in result.criteria if criterion.hit}
    assert set(case.get("hits", [])) <= hit, f"faltou: {set(case.get('hits', [])) - hit}"
    assert not set(case.get("misses", [])) & hit, f"a mais: {set(case.get('misses', [])) & hit}"

"""Quem não sabe responder também chega ao fim: a rodada anda com custo, nunca em círculo."""

from pathlib import Path

import pytest

from oncall_quest.backend.domain.scenario import ActionKind, Round, TermAlias
from oncall_quest.backend.services.graph import GraphNavigator
from oncall_quest.backend.services.scenario_loader import ScenarioLoader

SCENARIOS_DIR = Path(__file__).resolve().parents[1] / "scenarios"
STACKS = ScenarioLoader(SCENARIOS_DIR).load_stacks("natal-2026")
ROUNDS = [
    pytest.param(round_, scenario.stack.terms, id=f"{stack_id}-{round_.id}")
    for stack_id, scenario in STACKS.items()
    for round_ in scenario.rounds
]
# O caminho mais longo de quem erra tudo na rodada 1 tem 13 nós; a folga cobre os botões.
MAX_STEPS = 25


@pytest.mark.parametrize("answer", ["não sei", "não faço ideia, me ajuda", "vou almoçar"])
@pytest.mark.parametrize("with_artifacts", [False, True], ids=["sem-telas", "com-telas"])
@pytest.mark.parametrize(("round_", "terms"), ROUNDS)
def test_clueless_player_reaches_an_ending(
    round_: Round, terms: list[TermAlias], with_artifacts: bool, answer: str
):
    """Repetir uma resposta que não ajuda leva a um desfecho em um número limitado de passos."""
    nodes = {node.id: node for node in round_.nodes}
    opened = {artifact.id for artifact in round_.artifacts} if with_artifacts else set()
    assert round_.start is not None
    node = nodes[round_.start]
    path = [node.id]
    while node.ending is None and len(path) <= MAX_STEPS:
        replies = [action for action in node.actions if action.kind == ActionKind.REPLY]
        action = replies[0] if replies else node.actions[0]
        text = answer if replies else None
        node = nodes[GraphNavigator.next_node_id(node, action, text, opened, set(path), terms)]
        path.append(node.id)
    assert node.ending is not None, f"girou em círculo: {' > '.join(path[-5:])}"

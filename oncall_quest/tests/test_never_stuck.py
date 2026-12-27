"""Quem não sabe responder também chega ao fim: a rodada anda com custo, nunca em círculo."""

from pathlib import Path

import pytest

from oncall_quest.backend.domain.scenario import ActionKind, Ending, Node, Round, TermAlias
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


def walk(
    round_: Round, terms: list[TermAlias], opened: set[str], answers: list[str], fallback: str
) -> list[Node]:
    """Joga a rodada com `answers` em ordem e, quando acabam, repete `fallback`."""
    nodes = {node.id: node for node in round_.nodes}
    pending = list(answers)
    assert round_.start is not None
    path = [nodes[round_.start]]
    while path[-1].ending is None and len(path) <= MAX_STEPS:
        node = path[-1]
        replies = [action for action in node.actions if action.kind == ActionKind.REPLY]
        action = replies[0] if replies else node.actions[0]
        text = (pending.pop(0) if pending else fallback) if replies else None
        visited = {step.id for step in path}
        path.append(nodes[GraphNavigator.next_node_id(node, action, text, opened, visited, terms)])
    return path


@pytest.mark.parametrize("answer", ["não sei", "não faço ideia, me ajuda", "vou almoçar"])
@pytest.mark.parametrize("with_artifacts", [False, True], ids=["sem-telas", "com-telas"])
@pytest.mark.parametrize(("round_", "terms"), ROUNDS)
def test_clueless_player_reaches_an_ending(
    round_: Round, terms: list[TermAlias], with_artifacts: bool, answer: str
):
    """Repetir uma resposta que não ajuda leva a um desfecho em um número limitado de passos."""
    opened = {artifact.id for artifact in round_.artifacts} if with_artifacts else set()
    path = walk(round_, terms, opened, [], answer)
    last_steps = " > ".join(node.id for node in path[-5:])
    assert path[-1].ending is not None, f"girou em círculo: {last_steps}"
    assert path[-1].ending != Ending.GOOD


@pytest.mark.parametrize("stack_id", STACKS)
def test_stumbling_at_the_opening_does_not_block_the_good_ending(stack_id: str):
    """Errar a abertura da rodada 2 duas vezes custa tempo, mas quem se recupera termina bem."""
    scenario = STACKS[stack_id]
    round_ = next(item for item in scenario.rounds if item.id == "r02")
    opened = {artifact.id for artifact in round_.artifacts}
    answers = [
        "não sei",
        "não faço ideia, me ajuda",
        "Desligar a flag leva 30 segundos e não precisa de deploy; o rollback leva uns 10 minutos "
        "e também é seguro, porque o PR não tem migration.",
        "Trava o HPA: cada pod novo abre mais conexões e o banco já está no limite de 500.",
        "Adia a campanha até o 5xx ficar abaixo de 1% por 15 minutos.",
        "Vou olhar o 5xx, as conexões do banco e o backlog da fila.",
    ]
    path = walk(round_, scenario.stack.terms, opened, answers, "não sei")
    assert "n-abertura-raso" in {node.id for node in path}
    assert path[-1].ending == Ending.GOOD, " > ".join(node.id for node in path)

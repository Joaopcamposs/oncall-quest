"""Regras puras do grafo: ações disponíveis e escolha de próximo nó."""

from pathlib import Path

import pytest

from oncall.domain.scenario import (
    Action,
    ActionKind,
    Ending,
    Node,
    Outcome,
    Round,
    RoundMode,
    Route,
)
from oncall.services.graph import DurationParser, GraphNavigator, GraphValidator
from oncall.services.scenario_loader import ScenarioLoader

FIXTURES = Path(__file__).parent / "fixtures"


def graph_round():
    """Carrega a rodada em grafo da fixture `graph`."""
    return ScenarioLoader(FIXTURES).load("graph").rounds[0]


def test_reply_route_matches_normalized_text():
    rnd = graph_round()
    node = next(n for n in rnd.nodes if n.id == rnd.start)
    action = next(a for a in node.actions if a.id == "a-status")
    target = GraphNavigator.next_node_id(
        node, action, "Vou AUMENTAR o max_connections", set(), {node.id}
    )
    assert target == "n-maxconn"


def test_reply_route_requires_opened():
    rnd = graph_round()
    node = next(n for n in rnd.nodes if n.id == rnd.start)
    action = next(a for a in node.actions if a.id == "a-status")
    assert (
        GraphNavigator.next_node_id(node, action, "O pool esgotou", set(), {node.id}) == "n-cobra"
    )
    assert (
        GraphNavigator.next_node_id(node, action, "O pool esgotou", {"g-stack"}, {node.id})
        == "n-call"
    )


def test_investigate_without_goto_stays():
    rnd = graph_round()
    node = next(n for n in rnd.nodes if n.id == rnd.start)
    action = next(a for a in node.actions if a.id == "a-sentry")
    assert GraphNavigator.next_node_id(node, action, None, set(), {node.id}) == node.id


def test_action_hidden_until_requires_opened():
    rnd = graph_round()
    node = next(n for n in rnd.nodes if n.id == rnd.start)
    before = [a.id for a in GraphNavigator.available_actions(node, set(), {node.id})]
    assert "a-revert" not in before
    after = [a.id for a in GraphNavigator.available_actions(node, {"g-code"}, {node.id})]
    assert "a-revert" in after


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("me da 2 minutos", 120),
        ("dois minutos", 120),
        ("30 segundos", 30),
        ("5min", 300),
        ("um minutinho", 60),
        ("meio minuto", 30),
        ("meio min", 30),
        ("uma hora", 600),
        ("meia hora", 600),
        ("10 segundos", 30),
        ("ok", None),
    ],
)
def test_duration_parser(text: str, expected: int | None):
    assert DurationParser.seconds_in(text) == expected


def _minimal_round(mid_default_goto: str) -> Round:
    """Fixture mínima em grafo para validar profundidade de rota padrão."""
    return Round(
        id="r01",
        order=1,
        title="Teste",
        clock="21h00",
        mode=RoundMode.GRAPH,
        narrative="Narrativa",
        rubric=[],
        start="n-start",
        nodes=[
            Node(
                id="n-start",
                actions=[
                    Action(
                        id="a-start",
                        kind=ActionKind.REPLY,
                        label="Responder",
                        to="rafael",
                        prompt="?",
                        routes=[Route(goto="n-mid")],
                    )
                ],
            ),
            Node(
                id="n-mid",
                actions=[
                    Action(
                        id="a-mid",
                        kind=ActionKind.REPLY,
                        label="Continuar",
                        to="rafael",
                        prompt="?",
                        routes=[
                            Route(match=[["ok"]], goto="n-end"),
                            Route(goto=mid_default_goto),
                        ],
                    )
                ],
            ),
            Node(
                id="n-end",
                ending=Ending.GOOD,
                outcome=Outcome(explanation="ok"),
            ),
        ],
    )


def test_default_route_cannot_go_to_shallower_node():
    errors = GraphValidator.validate(_minimal_round("n-start"))
    assert any("rota padrão" in e and "n-mid" in e and "n-start" in e for e in errors)


def test_default_route_can_stay_on_same_node():
    assert GraphValidator.validate(_minimal_round("n-mid")) == []


def test_r01_dono_sem_llm_reaches_causa_path_without_returning_to_alerta():
    scenario = ScenarioLoader(Path(__file__).resolve().parents[1] / "scenarios").load("natal-2026")
    r01 = scenario.rounds[0]
    gp = next(g for g in r01.golden_paths if g.name == "dono-sem-llm")
    nodes = {n.id: n for n in r01.nodes}
    assert r01.start is not None
    current = r01.start
    opened: set[str] = set()
    visited = {current}
    path = [current]
    for turn in gp.turns:
        opened.update(turn.open)
        node = nodes[current]
        action = next(a for a in node.actions if a.id == turn.action)
        current = GraphNavigator.next_node_id(node, action, turn.text, opened, visited)
        visited.add(current)
        path.append(current)
    assert "n-alerta" not in path[1:]
    assert "n-q-escala-causa" in path
    assert "n-q-pr-causa-ok" in path


def test_r01_status_pool_without_artifact_or_deadline_advances():
    scenario = ScenarioLoader(Path(__file__).resolve().parents[1] / "scenarios").load("natal-2026")
    r01 = scenario.rounds[0]
    node = next(n for n in r01.nodes if n.id == "n-alerta")
    action = next(a for a in node.actions if a.id == "a-status")
    target = GraphNavigator.next_node_id(
        node, action, "ta estourando a quantidade de conexoes", set(), {"n-alerta"}
    )
    assert target == "n-q-escala-ok"


def test_r01_escala_ok_manda_subir_pods_goes_to_raso():
    scenario = ScenarioLoader(Path(__file__).resolve().parents[1] / "scenarios").load("natal-2026")
    r01 = scenario.rounds[0]
    node = next(n for n in r01.nodes if n.id == "n-q-escala-ok")
    action = next(a for a in node.actions if a.id == "a-escala-ok")
    target = GraphNavigator.next_node_id(
        node, action, "pode subir mais pods", set(), {"n-alerta", "n-q-escala-ok"}
    )
    assert target == "n-q-pr-raso"


def test_r01_escala_ok_negating_more_pods_does_not_go_to_raso():
    scenario = ScenarioLoader(Path(__file__).resolve().parents[1] / "scenarios").load("natal-2026")
    r01 = scenario.rounds[0]
    node = next(n for n in r01.nodes if n.id == "n-q-escala-ok")
    action = next(a for a in node.actions if a.id == "a-escala-ok")
    target = GraphNavigator.next_node_id(
        node,
        action,
        "nao, cada pod abre mais conexao e o banco so aguenta 500",
        set(),
        {"n-alerta", "n-q-escala-ok"},
    )
    assert target != "n-q-pr-raso"


def test_r01_no_route_or_goto_returns_to_alerta():
    scenario = ScenarioLoader(Path(__file__).resolve().parents[1] / "scenarios").load("natal-2026")
    r01 = scenario.rounds[0]
    for node in r01.nodes:
        for action in node.actions:
            assert action.goto != "n-alerta", f"{node.id}/{action.id} volta para n-alerta"
            for route in action.routes:
                assert route.goto != "n-alerta", f"{node.id}/{action.id} rota volta para n-alerta"

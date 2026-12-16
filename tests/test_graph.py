"""Regras puras do grafo: ações disponíveis e escolha de próximo nó."""

from pathlib import Path

from oncall.services.graph import GraphNavigator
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

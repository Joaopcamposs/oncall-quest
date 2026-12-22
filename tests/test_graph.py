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


@pytest.fixture(scope="module")
def natal_r01():
    """Carrega uma vez a rodada 1 do cenário real `natal-2026`."""
    return (
        ScenarioLoader(Path(__file__).resolve().parents[1] / "scenarios")
        .load("natal-2026")
        .rounds[0]
    )


def test_r01_dono_sem_llm_reaches_causa_path_without_returning_to_alerta(natal_r01: Round):
    gp = next(g for g in natal_r01.golden_paths if g.name == "dono-sem-llm")
    nodes = {n.id: n for n in natal_r01.nodes}
    assert natal_r01.start is not None
    current = natal_r01.start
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


@pytest.mark.parametrize(
    ("action_id", "text", "expected"),
    [
        # Pergunta 1
        ("a-status", "ta estourando a quantidade de conexoes", "n-q-escala-ok"),
        ("a-status", "muita query na home", "n-q-escala-causa"),
        ("a-status", "tem um for fazendo query por restaurante", "n-q-escala-causa"),
        ("a-status", "banco no limite, 478 de 500", "n-q-escala-ok"),
        ("a-status", "vou olhar", "n-investigando"),
        ("a-status", "calma ai", "n-investigando"),
        ("a-inv-status", "muita query na home", "n-q-escala-causa"),
        ("a-inv-status", "tem um for fazendo query por restaurante", "n-q-escala-causa"),
        ("a-inv-status", "banco no limite, 478 de 500", "n-q-escala-ok"),
        ("a-erro-2", "muita query na home", "n-q-escala-causa"),
        ("a-erro-2", "tem um for fazendo query por restaurante", "n-q-escala-causa"),
        ("a-erro-2", "banco no limite, 478 de 500", "n-q-escala-ok"),
        # Pergunta 2: recusas sem motivo -> parcial (ou causa-ok em a-escala-causa)
        ("a-escala-ok", "não", "n-q-pr-parcial"),
        ("a-escala-ok", "nao deixa", "n-q-pr-parcial"),
        ("a-escala-ok", "segura", "n-q-pr-parcial"),
        ("a-escala-ok", "de jeito nenhum", "n-q-pr-parcial"),
        ("a-escala-ok", "não, o problema é o banco e não a API", "n-q-pr-parcial"),
        ("a-escala-ok", "deixa não", "n-q-pr-parcial"),
        ("a-escala-ok", "negativo", "n-q-pr-parcial"),
        ("a-escala-ok", "não, deixa como ta", "n-q-pr-parcial"),
        ("a-escala-ok", "espera", "n-q-pr-parcial"),
        ("a-escala-causa", "não", "n-q-pr-causa-ok"),
        ("a-escala-ok", "nao sei", "n-q-pr-raso"),
        # Pergunta 2: completos (conta, limite 500 ou CPU baixa)
        ("a-escala-ok", "nao, 14x4x20 da 1120 e o banco so aguenta 500", "n-q-pr-ok"),
        ("a-escala-ok", "nao, cada pod abre mais conexao e o banco so aguenta 500", "n-q-pr-ok"),
        (
            "a-escala-ok",
            "melhor não subir, vai abrir mais conexões e o banco ta no limite de 500",
            "n-q-pr-ok",
        ),
        ("a-escala-ok", "não, 14x40=560 passa de 500", "n-q-pr-ok"),
        ("a-escala-ok", "não adianta subir pods, a cpu ta em 38%", "n-q-pr-ok"),
        ("a-escala-ok", "nao, 14 pods x 80 conexoes passa do limite", "n-q-pr-ok"),
        # Pergunta 2: parciais com motivo
        ("a-escala-ok", "não, vai piorar", "n-q-pr-parcial"),
        ("a-escala-ok", "não, cada pod abre mais conexão", "n-q-pr-parcial"),
        ("a-escala-ok", "não sobe. trava o hpa", "n-q-pr-parcial"),
        # Pergunta 2: autoriza subir -> raso
        ("a-escala-ok", "sim", "n-q-pr-raso"),
        ("a-escala-ok", "pode", "n-q-pr-raso"),
        ("a-escala-ok", "deixa", "n-q-pr-raso"),
        ("a-escala-ok", "pode subir", "n-q-pr-raso"),
        ("a-escala-ok", "sobe sim, alivia as conexões", "n-q-pr-raso"),
        ("a-escala-ok", "sobe mais uns 5 pods", "n-q-pr-raso"),
        ("a-escala-ok", "acho que sim, mais pods ajudam", "n-q-pr-raso"),
        ("a-escala-ok", "sim, mas so 2", "n-q-pr-raso"),
        ("a-escala-ok", "não vejo problema, pode subir", "n-q-pr-raso"),
        ("a-escala-ok", "por que não? sobe", "n-q-pr-raso"),
        ("a-escala-ok", "não sei, acho que pode", "n-q-pr-raso"),
        ("a-escala-ok", "nao precisa segurar, sobe", "n-q-pr-raso"),
        # Pergunta 3
        ("a-pr-ok", "staging tinha poucos dados", "n-q-agora-parcial"),
        ("a-pr-parcial", "volume de dados", "n-q-agora-parcial"),
        ("a-pr-raso", "staging tinha poucos dados", "n-q-agora-parcial"),
        ("a-pr-causa-ok", "chama um serviço externo no meio", "n-q-agora-ok"),
        ("a-pr-causa-raso", "chama um serviço externo no meio", "n-q-agora-ok"),
        # Rollback cego: N+1 vence PR/deploy
        ("a-rb-reply", "o PR 2231 trouxe um n+1", "n-q-escala-causa"),
    ],
)
def test_r01_short_player_routes(natal_r01: Round, action_id: str, text: str, expected: str):
    node = next(n for n in natal_r01.nodes if any(a.id == action_id for a in n.actions))
    action = next(a for a in node.actions if a.id == action_id)
    target = GraphNavigator.next_node_id(node, action, text, set(), {"n-alerta", node.id})
    assert target == expected


def test_r01_no_route_or_goto_returns_to_alerta(natal_r01: Round):
    for node in natal_r01.nodes:
        for action in node.actions:
            assert action.goto != "n-alerta", f"{node.id}/{action.id} volta para n-alerta"
            for route in action.routes:
                assert route.goto != "n-alerta", f"{node.id}/{action.id} rota volta para n-alerta"

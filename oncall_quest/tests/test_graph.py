"""Regras puras do grafo: ações disponíveis e escolha de próximo nó."""

from pathlib import Path

import pytest

from oncall_quest.backend.domain.scenario import (
    Action,
    ActionKind,
    Ending,
    Node,
    Outcome,
    Round,
    RoundMode,
    Route,
)
from oncall_quest.backend.services.graph import DurationParser, GraphNavigator, GraphValidator
from oncall_quest.backend.services.scenario_loader import ScenarioLoader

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
        # Pergunta 1: aumento (sintoma) não derruba o banco
        ("a-status", "aumento de conexoes no banco", "n-q-escala-ok"),
        ("a-status", "teve um aumento de conexoes no banco", "n-q-escala-ok"),
        ("a-inv-status", "aumento de conexoes no banco", "n-q-escala-ok"),
        ("a-erro-2", "teve um aumento de conexoes no banco", "n-q-escala-ok"),
        # Pergunta 2: recusas sem motivo -> n-q-piora
        ("a-escala-ok", "não", "n-q-piora"),
        ("a-escala-ok", "nao deixa", "n-q-piora"),
        ("a-escala-ok", "segura", "n-q-piora"),
        ("a-escala-ok", "de jeito nenhum", "n-q-piora"),
        ("a-escala-ok", "não, o problema é o banco e não a API", "n-q-piora"),
        ("a-escala-ok", "deixa não", "n-q-piora"),
        ("a-escala-ok", "negativo", "n-q-piora"),
        ("a-escala-ok", "não, deixa como ta", "n-q-piora"),
        ("a-escala-ok", "espera", "n-q-piora"),
        ("a-escala-ok", "acho que nao resolve", "n-q-piora"),
        ("a-escala-causa", "não", "n-q-piora"),
        ("a-escala-ok", "nao sei", "n-q-pr-raso"),
        # Pergunta 2: completos (conta ou limite do banco)
        ("a-escala-ok", "nao, 14x4x20 da 1120 e o banco so aguenta 500", "n-q-pr-ok"),
        ("a-escala-ok", "nao, cada pod abre mais conexao e o banco so aguenta 500", "n-q-pr-ok"),
        (
            "a-escala-ok",
            "melhor não subir, vai abrir mais conexões e o banco ta no limite de 500",
            "n-q-pr-ok",
        ),
        ("a-escala-ok", "não, 14x40=560 passa de 500", "n-q-pr-ok"),
        ("a-escala-ok", "nao, 14 pods x 80 conexoes passa do limite", "n-q-pr-ok"),
        ("a-escala-ok", "nao cabe no banco", "n-q-pr-ok"),
        ("a-escala-ok", "o banco nao aguenta", "n-q-pr-ok"),
        ("a-escala-ok", "nao adianta, o banco ta no limite", "n-q-pr-ok"),
        ("a-escala-ok", "nao, o banco ja ta cheio", "n-q-pr-ok"),
        ("a-escala-ok", "nao cabe mais conexao no banco", "n-q-pr-ok"),
        ("a-escala-ok", "o banco nao aguenta mais conexao", "n-q-pr-ok"),
        # Pergunta 2: só CPU -> n-q-piora-cpu
        ("a-escala-ok", "não adianta subir pods, a cpu ta em 38%", "n-q-piora-cpu"),
        ("a-escala-ok", "a cpu nao esta sobrecarregada", "n-q-piora-cpu"),
        ("a-escala-ok", "nao falta maquina", "n-q-piora-cpu"),
        ("a-escala-ok", "cpu em 38%", "n-q-piora-cpu"),
        # Pergunta 2: diz que piora sem motivo -> n-q-piora-porque
        ("a-escala-ok", "não, vai piorar", "n-q-piora-porque"),
        ("a-escala-ok", "so piora", "n-q-piora-porque"),
        ("a-escala-ok", "nao, vai sobrecarregar mais o banco", "n-q-piora-porque"),
        # Pergunta 2: mais conexão sem limite -> n-q-cabe; outro motivo -> n-q-piora
        ("a-escala-ok", "não, cada pod abre mais conexão", "n-q-cabe"),
        ("a-escala-ok", "não sobe. trava o hpa", "n-q-piora"),
        # Pergunta 2: acompanhamento
        ("a-cabe", "nao", "n-q-pr-ok"),
        ("a-cabe", "nao cabe", "n-q-pr-ok"),
        ("a-cabe", "nao cabe nao", "n-q-pr-ok"),
        ("a-cabe", "acho que nao", "n-q-pr-ok"),
        ("a-cabe", "passa do limite", "n-q-pr-ok"),
        ("a-cabe", "ja ta no limite", "n-q-pr-ok"),
        ("a-cabe", "sim", "n-q-pr-parcial"),
        ("a-cabe", "cabe", "n-q-pr-parcial"),
        ("a-cabe", "nao sei", "n-q-pr-parcial"),
        ("a-cabe", "acho que cabe", "n-q-pr-parcial"),
        ("a-piora-cpu", "piora, cada pod abre mais conexao", "n-q-pr-ok"),
        ("a-piora-cpu", "piora pq o banco ta no limite", "n-q-pr-ok"),
        ("a-piora-cpu", "piora, cada pod consome conexao do banco", "n-q-pr-ok"),
        ("a-piora-cpu", "aumenta as conexoes", "n-q-pr-ok"),
        ("a-piora-cpu", "abre mais conexao", "n-q-pr-ok"),
        ("a-piora-cpu", "piora", "n-q-pr-parcial"),
        ("a-piora-cpu", "nao sei", "n-q-pr-parcial"),
        ("a-piora-cpu", "nao ajuda", "n-q-pr-parcial"),
        ("a-piora", "cada pod abre mais conexao", "n-q-pr-ok"),
        ("a-piora", "piora pq o banco ta no limite", "n-q-pr-ok"),
        ("a-piora", "piora, cada pod consome conexao do banco", "n-q-pr-ok"),
        ("a-piora", "aumenta as conexoes", "n-q-pr-ok"),
        ("a-piora", "abre mais conexao", "n-q-pr-ok"),
        ("a-piora", "piora", "n-q-pr-parcial"),
        ("a-piora", "nao sei", "n-q-pr-parcial"),
        ("a-piora", "nao ajuda", "n-q-pr-parcial"),
        ("a-piora-porque", "piora pq o banco ta no limite", "n-q-pr-ok"),
        ("a-piora-porque", "piora, cada pod consome conexao do banco", "n-q-pr-ok"),
        ("a-piora-porque", "aumenta as conexoes", "n-q-pr-ok"),
        ("a-piora-porque", "abre mais conexao", "n-q-pr-ok"),
        ("a-piora-porque", "piora", "n-q-pr-parcial"),
        ("a-piora-porque", "nao sei", "n-q-pr-parcial"),
        ("a-piora-porque", "nao ajuda", "n-q-pr-parcial"),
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
        ("a-pr-ok", "query n+1 pesada", "n-q-prende"),
        ("a-pr-ok", "falta indice", "n-q-home"),
        ("a-pr-ok", "chama servico de banners externo", "n-q-queries"),
        ("a-pr-ok", "staging tinha poucos dados", "n-q-home"),
        ("a-pr-parcial", "volume de dados", "n-q-home"),
        ("a-pr-raso", "staging tinha poucos dados", "n-q-home"),
        ("a-prende", "chama servico de banners externo", "n-q-agora-ok"),
        ("a-prende", "nao sei", "n-q-agora-parcial"),
        ("a-queries", "query n+1 pesada", "n-q-agora-ok"),
        ("a-queries", "nao sei", "n-q-agora-parcial"),
        ("a-home", "n+1 e chamada externa de banners", "n-q-agora-ok"),
        ("a-home", "query n+1", "n-q-agora-parcial"),
        ("a-home", "nao sei", "n-q-agora-raso"),
        ("a-pr-causa-ok", "chama um serviço externo no meio", "n-q-agora-ok"),
        ("a-pr-causa-raso", "chama um serviço externo no meio", "n-q-agora-ok"),
        # Pergunta 4: prazo e aumenta-vago
        ("a-agora-ok", "desligar a flag e te volto em 10 minutos", "n-fim-bom"),
        ("a-agora-ok", "desligar a flag e te volto as 21h20", "n-fim-bom"),
        ("a-agora-ok", "desligar a flag", "n-q-prazo"),
        ("a-agora-ok", "nao sei", "n-q-acao"),
        ("a-agora-ok", "aumentar o pool_size", "n-q-onde"),
        (
            "a-agora-ok",
            "desativar flag da nova feature, aumentar conexoes e fazer revert",
            "n-q-onde-flag",
        ),
        ("a-agora-ok", "fazer revert e aumentar conexoes", "n-q-onde-resto"),
        ("a-agora-ok", "fazer revert, aumentar conexoes e te volto as 21h20", "n-q-onde-prazo"),
        ("a-onde-flag", "no pool", "n-q-prazo-sem-conexao"),
        ("a-onde-flag", "em 10 minutos", "n-fim-bom"),
        ("a-onde-flag", "no banco", "n-alt-maxconn"),
        ("a-onde-resto", "no banco", "n-alt-maxconn"),
        ("a-onde-resto", "no pool", "n-q-prazo-sem-conexao"),
        ("a-onde-prazo", "no banco", "n-alt-maxconn"),
        ("a-onde-prazo", "no pool", "n-fim-bom"),
        ("a-onde", "no banco", "n-alt-maxconn"),
        ("a-onde", "desligar a flag", "n-q-prazo"),
        ("a-onde", "desligar a flag em 10 min", "n-fim-bom"),
        ("a-onde", "nao sei", "n-q-acao"),
        ("a-acao", "aumentar conexoes", "n-fim-vago"),
        ("a-acao", "revert e aumenta o pool", "n-q-prazo-sem-conexao"),
        ("a-acao", "revert e aumenta o pool, volto as 21h20", "n-fim-bom"),
        ("a-acao", "desligar a flag", "n-q-prazo"),
        ("a-acao", "desligar a flag as 21h20", "n-fim-bom"),
        ("a-acao", "desligar a flag em dez minutos", "n-fim-bom"),
        ("a-acao", "desligar a flag em meia hora", "n-fim-bom"),
        ("a-acao", "desligar a flag as nove e vinte", "n-fim-bom"),
        ("a-acao", "desligar a flag daqui a 10 minutos", "n-fim-bom"),
        ("a-acao", "nao sei", "n-fim-vago"),
        ("a-acao-recuo", "revert e aumenta o pool", "n-q-prazo-sem-conexao"),
        ("a-acao-recuo", "revert e aumenta o pool, volto as 21h20", "n-fim-recuperado"),
        ("a-acao-recuo", "desligar a flag em 10 min", "n-fim-recuperado"),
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


@pytest.mark.parametrize(
    ("action_id", "text", "expected"),
    [
        # aumenta-vago: casa
        ("a-status", "aumentar conexoes", "n-q-onde-cedo"),
        ("a-status", "aumenta as conexoes", "n-q-onde-cedo"),
        ("a-status", "aumentar o numero de conexoes", "n-q-onde-cedo"),
        ("a-status", "subir a quantidade de conexoes", "n-q-onde-cedo"),
        ("a-status", "aumentar o pool", "n-q-onde-cedo"),
        ("a-status", "aumentar o pool_size", "n-q-onde-cedo"),
        ("a-status", "colocar mais conexoes", "n-q-onde-cedo"),
        ("a-inv-status", "aumentar conexoes", "n-q-onde-cedo"),
        ("a-erro-2", "aumentar o pool", "n-q-onde-cedo"),
        # aumenta-vago: NÃO casa sintoma nem consequência
        ("a-status", "aumentou as conexoes", "n-q-escala-ok"),
        ("a-status", "aumento de conexoes", "n-q-escala-ok"),
        ("a-status", "as conexoes tao aumentando", "n-q-escala-ok"),
        ("a-status", "mais pod vai aumentar as conexoes", "n-q-escala-ok"),
        ("a-status", "isso so aumenta as conexoes", "n-q-escala-ok"),
        ("a-status", "nao aumentar conexoes", "n-q-escala-ok"),
        ("a-status", "sem aumentar o pool", "n-q-escala-ok"),
        # diz-banco: casa e não casa
        ("a-onde-cedo", "no banco", "n-alt-maxconn"),
        ("a-onde-cedo", "no postgres", "n-alt-maxconn"),
        ("a-onde-cedo", "no cloud sql", "n-alt-maxconn"),
        ("a-onde-cedo", "no max_connections", "n-alt-maxconn"),
        ("a-onde-cedo", "no limite do banco", "n-alt-maxconn"),
        ("a-onde-cedo", "no banco nao", "n-q-escala-ok"),
        ("a-onde-cedo", "nao no banco", "n-q-escala-ok"),
        ("a-onde-cedo", "nao mexe no banco", "n-q-escala-ok"),
        ("a-onde-cedo", "o banco nao aguenta", "n-q-escala-ok"),
        ("a-onde-flag", "no postgres", "n-alt-maxconn"),
        ("a-onde-flag", "no banco nao", "n-q-prazo-sem-conexao"),
        ("a-onde-flag", "o banco nao aguenta", "n-q-prazo-sem-conexao"),
    ],
)
def test_r01_aumenta_vago_and_diz_banco_routes(
    natal_r01: Round, action_id: str, text: str, expected: str
):
    node = next(n for n in natal_r01.nodes if any(a.id == action_id for a in n.actions))
    action = next(a for a in node.actions if a.id == action_id)
    target = GraphNavigator.next_node_id(node, action, text, set(), {"n-alerta", node.id})
    assert target == expected


def test_r01_structural_no_probe_short_good_and_bounded_paths():
    from collections import deque

    stacks = ScenarioLoader(Path(__file__).resolve().parents[1] / "scenarios").load_stacks(
        "natal-2026"
    )
    for stack_id, scenario in stacks.items():
        r01 = scenario.rounds[0]
        assert not [c.id for c in r01.rubric if c.probe], f"{stack_id} r01 ainda tem probe"

    r01 = stacks["python"].rounds[0]
    nodes = {n.id: n for n in r01.nodes}
    assert r01.start is not None

    # Nenhuma rota usa opened
    for node in r01.nodes:
        for action in node.actions:
            for route in action.routes:
                assert not route.opened, f"{node.id}/{action.id} usa opened"

    # Sem ciclos e caminho limitado sem n-alt-maxconn
    edges: dict[str, set[str]] = {}
    for node in r01.nodes:
        if node.id == "n-alt-maxconn" or node.ending is not None:
            continue
        targets: set[str] = set()
        for action in node.actions:
            if action.goto and action.goto != "n-alt-maxconn":
                targets.add(action.goto)
            for route in action.routes:
                if route.goto != "n-alt-maxconn":
                    targets.add(route.goto)
        edges[node.id] = targets

    # Caminho mínimo até n-fim-bom = 4 respostas
    queue: deque[tuple[str, int]] = deque([(r01.start, 0)])
    seen = {r01.start}
    shortest = None
    while queue:
        current, dist = queue.popleft()
        if current == "n-fim-bom":
            shortest = dist
            break
        for nxt in edges.get(current, ()):
            if nxt not in seen:
                seen.add(nxt)
                queue.append((nxt, dist + 1))
    assert shortest == 4

    # Caminho mais longo sem n-alt-maxconn (sem ciclos; inclui acompanhamentos de Q1..Q4)
    memo: dict[str, int] = {}
    visiting: set[str] = set()

    def longest(node_id: str) -> int:
        if nodes[node_id].ending is not None:
            return 0
        if node_id in memo:
            return memo[node_id]
        assert node_id not in visiting, f"ciclo detectado em {node_id}"
        visiting.add(node_id)
        best = max((1 + longest(nxt) for nxt in edges.get(node_id, ())), default=0)
        visiting.remove(node_id)
        memo[node_id] = best
        return best

    assert longest(r01.start) <= 13


def test_r01_dono_aumenta_conexoes_api_regression(frontend_dir: Path):
    """Regressão da partida real do dono: sem probe e pontuando c-pool, c-n1, c-cpu e c-comms."""
    from fastapi.testclient import TestClient

    from oncall_quest.backend.main import create_app
    from oncall_quest.backend.settings import Settings

    scenarios_dir = Path(__file__).resolve().parents[1] / "scenarios"
    settings = Settings(
        database_url="sqlite://", scenarios_dir=scenarios_dir, frontend_dir=frontend_dir
    )
    with TestClient(create_app(settings)) as client:
        session = client.post(
            "/api/sessions", json={"scenario_id": "natal-2026", "stack": "python"}
        )
        assert session.status_code == 201
        sid = session.json()["session_id"]
        for aid in ("stacktrace-sentry", "code-home"):
            assert client.post(f"/api/sessions/{sid}/artifacts/{aid}/open").status_code == 204

        steps = [
            ("a-status", "estourando pool de conexoes", "n-q-escala-ok"),
            ("a-escala-ok", "nao vai resolver, a cpu nao esta sobrecarregada", "n-q-piora-cpu"),
            ("a-piora-cpu", "piora, cada pod abre mais conexao", "n-q-pr-ok"),
            ("a-pr-ok", "query n+1 pesada", "n-q-prende"),
            ("a-prende", "nao sei", "n-q-agora-parcial"),
            (
                "a-agora-parcial",
                "desativar flag da nova feature, aumentar conexoes e fazer revert",
                "n-q-onde-flag",
            ),
            ("a-onde-flag", "no pool", "n-q-prazo-sem-conexao"),
            ("a-prazo-sem-conexao", "em 10 minutos", "n-fim-bom"),
        ]
        last: dict = {}
        for action_id, text, expected_node in steps:
            resp = client.post(
                f"/api/sessions/{sid}/rounds/r01/turns",
                json={"action_id": action_id, "text": text},
            )
            assert resp.status_code == 200
            last = resp.json()
            assert last["node_id"] == expected_node
            assert last["probe"] is None

        result = last["result"]
        assert result is not None
        assert result["ending"] == "good"
        hits = {c["id"] for c in result["criteria"] if c["hit"]}
        assert {"c-pool", "c-n1", "c-cpu", "c-comms"} <= hits


def test_default_route_allows_shallower_ending_but_rejects_shallower_node():
    """Rota padrão para desfecho mais raso é permitida; para nó comum mais raso é barrada."""
    from oncall_quest.backend.domain.scenario import NodeMessage

    base_outcome = Outcome(explanation="ok")
    round_to_ending = Round(
        id="r-end",
        order=1,
        title="t",
        clock="21h00",
        mode=RoundMode.GRAPH,
        narrative="n",
        rubric=[],
        start="n0",
        nodes=[
            Node(
                id="n0",
                clock="21h00",
                messages=[NodeMessage.model_validate({"from": "rafael", "text": "oi"})],
                actions=[
                    Action(
                        id="a0",
                        kind=ActionKind.REPLY,
                        label="l",
                        routes=[
                            Route(match=[["fim"]], goto="n-fim"),
                            Route(goto="n1"),
                        ],
                    )
                ],
            ),
            Node(
                id="n1",
                clock="21h01",
                messages=[NodeMessage.model_validate({"from": "rafael", "text": "passo 1"})],
                actions=[
                    Action(
                        id="a1",
                        kind=ActionKind.REPLY,
                        label="l",
                        routes=[Route(goto="n2")],
                    )
                ],
            ),
            Node(
                id="n2",
                clock="21h02",
                messages=[NodeMessage.model_validate({"from": "rafael", "text": "passo 2"})],
                actions=[
                    Action(
                        id="a2",
                        kind=ActionKind.REPLY,
                        label="l",
                        routes=[Route(goto="n-fim")],
                    )
                ],
            ),
            Node(id="n-fim", clock="21h03", ending=Ending.GOOD, outcome=base_outcome),
        ],
    )
    assert GraphValidator.validate(round_to_ending) == []

    round_to_node = round_to_ending.model_copy(
        update={
            "nodes": [
                *round_to_ending.nodes[:2],
                Node(
                    id="n2",
                    clock="21h02",
                    messages=[NodeMessage.model_validate({"from": "rafael", "text": "passo 2"})],
                    actions=[
                        Action(
                            id="a2",
                            kind=ActionKind.REPLY,
                            label="l",
                            routes=[Route(goto="n0")],
                        )
                    ],
                ),
                round_to_ending.nodes[3],
            ]
        }
    )
    errors = GraphValidator.validate(round_to_node)
    assert any("volta para nó mais raso 'n0'" in err for err in errors)


@pytest.mark.parametrize("onde_node", ["n-q-onde-flag", "n-q-onde-resto", "n-q-onde-prazo"])
def test_r01_maxconn_assumir_after_onde_goes_to_prazo_recuo(natal_r01: Round, onde_node: str):
    """Após dar a ação em n-q-onde-*, recuar de max_connections vai para n-q-prazo-recuo."""
    node = next(n for n in natal_r01.nodes if n.id == "n-alt-maxconn")
    action = next(a for a in node.actions if a.id == "a-maxconn-assumir")
    target = GraphNavigator.next_node_id(
        node, action, "errei, segue sem mexer no banco", set(), {"n-alerta", onde_node, node.id}
    )
    assert target == "n-q-prazo-recuo"

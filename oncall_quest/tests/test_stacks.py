"""Testes de overlay por stack, canonicalização de termos e ausência de vazamento."""

import shutil
from pathlib import Path

import pytest
import yaml

from oncall_quest.backend.domain.scenario import (
    Criterion,
    CriterionKind,
    Ending,
    Node,
    Outcome,
    Round,
    RoundMode,
    TermAlias,
)
from oncall_quest.backend.services.scenario_loader import ScenarioError, ScenarioLoader
from oncall_quest.backend.services.scorer import RubricScorer, TextMatcher

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).parent / "fixtures"
SCENARIOS_DIR = ROOT / "scenarios"

PYTHON_MARKERS = (
    ".py",
    "sqlalchemy",
    "fastapi",
    "uvicorn",
    "queuepool",
    "get_db",
    "asyncpg",
    "pydantic",
    "def ",
)


def _non_python_scenarios() -> list[object]:
    """Coleta pares (cenário, stack) de stacks != python em `scenarios/`."""
    all_scenarios = ScenarioLoader(SCENARIOS_DIR).load_all()
    cases = []
    for scenario_id, stacks_map in all_scenarios.items():
        for stack_id, scenario in stacks_map.items():
            if stack_id != "python":
                cases.append(pytest.param(scenario, id=f"{scenario_id}-{stack_id}"))
    return cases


def _copy_graph_fixture(tmp_path: Path) -> Path:
    """Copia a fixture `graph` para `tmp_path` para testar erros de overlay."""
    dest = tmp_path / "graph"
    shutil.copytree(FIXTURES / "graph", dest)
    return dest


def test_overlay_replaces_artifact_and_node_text():
    stacks = ScenarioLoader(FIXTURES).load_stacks("graph")
    py = stacks["python"]
    java = stacks["java"]

    py_code = next(a for a in py.rounds[0].artifacts if a.id == "g-code")
    java_code = next(a for a in java.rounds[0].artifacts if a.id == "g-code")
    assert py_code.language == "python"
    assert py_code.content == "pool_size=5"
    assert java_code.language == "java"
    assert java_code.content == "maximumPoolSize=40"

    py_node = next(n for n in py.rounds[0].nodes if n.id == "n-call")
    java_node = next(n for n in java.rounds[0].nodes if n.id == "n-call")
    assert py_node.messages[0].text == "Entendi o pool. Qual o próximo passo?"
    assert java_node.messages[0].text == "Entendi o HikariPool. Qual o próximo passo?"


@pytest.mark.parametrize(
    ("section", "payload", "expected_id"),
    [
        ("artifacts", {"art-inexistente": {"content": "x"}}, "art-inexistente"),
        ("nodes", {"n-inexistente": {"messages": []}}, "n-inexistente"),
        (
            "nodes",
            {"n-start": {"actions": {"a-inexistente": {"label": "x"}}}},
            "a-inexistente",
        ),
        ("rubric", {"c-inexistente": {"feedback_hit": "x"}}, "c-inexistente"),
    ],
)
def test_overlay_unknown_id_is_error(
    tmp_path: Path, section: str, payload: dict[str, object], expected_id: str
):
    dest = _copy_graph_fixture(tmp_path)
    r01_path = dest / "stacks" / "java" / "rounds" / "r01.yaml"
    data = yaml.safe_load(r01_path.read_text(encoding="utf-8"))
    data[section] = payload
    r01_path.write_text(yaml.safe_dump(data), encoding="utf-8")

    with pytest.raises(ScenarioError, match=expected_id):
        ScenarioLoader(tmp_path).load_stacks("graph")


def test_overlay_requires_golden_paths(tmp_path: Path):
    dest = _copy_graph_fixture(tmp_path)
    r01_path = dest / "stacks" / "java" / "rounds" / "r01.yaml"
    data = yaml.safe_load(r01_path.read_text(encoding="utf-8"))
    data["golden_paths"] = []
    r01_path.write_text(yaml.safe_dump(data), encoding="utf-8")

    with pytest.raises(ScenarioError, match="golden_paths"):
        ScenarioLoader(tmp_path).load_stacks("graph")


def test_missing_round_overlay_is_error(tmp_path: Path):
    dest = _copy_graph_fixture(tmp_path)
    (dest / "stacks" / "java" / "rounds" / "r02.yaml").unlink()

    with pytest.raises(ScenarioError, match="r02"):
        ScenarioLoader(tmp_path).load_stacks("graph")


def test_canonicalize_whole_word():
    terms = [TermAlias(canonical="queuepool", variants=["hikaripool", "hikari"])]
    result = TextMatcher.canonicalize("hikaripool-1 esgotou e o hikariano", terms)
    assert result == "queuepool-1 esgotou e o hikariano"


def test_match_extra_is_alternative():
    criterion = Criterion(
        id="c-math",
        action_id="*",
        label="Conta do pool",
        kind=CriterionKind.CONCEPT,
        points=2,
        match=[["14 x 4 x 20", "1120"]],
        match_extra=[[[r"/\b14 ?[x*×] ?40\b/", r"/\b560\b/"]]],
        feedback_hit="Acertou",
        feedback_miss="Errou",
    )
    end_node = Node(
        id="n-end",
        ending=Ending.GOOD,
        outcome=Outcome(explanation="Ok"),
    )
    rnd = Round(
        id="r01",
        order=1,
        title="Teste",
        clock="21h00",
        mode=RoundMode.GRAPH,
        narrative="N",
        rubric=[criterion],
        start="n-end",
        nodes=[end_node],
    )
    result = RubricScorer().score_graph(
        rnd,
        [("a-status", "A conta dá 14 x 40 = 560 conexões")],
        set(),
        {"n-end"},
        end_node,
        [],
    )
    assert result.criteria[0].hit is True


@pytest.mark.parametrize("scenario", _non_python_scenarios())
def test_no_python_leak(scenario):
    texts: list[tuple[str, str]] = [
        ("summary", scenario.meta.summary),
        ("tags", " ".join(scenario.meta.tags)),
    ]
    for char in scenario.meta.characters:
        texts.append((f"character.{char.id}.role", char.role))
    for item in scenario.meta.glossary:
        texts.append((f"glossary.{item.term}", f"{item.term} {item.definition}"))
    for rnd in scenario.rounds:
        texts.append((f"{rnd.id}.narrative", rnd.narrative))
        for art in rnd.artifacts:
            texts.append((f"{rnd.id}.artifact.{art.id}", f"{art.title} {art.content}"))
        for node in rnd.nodes:
            for msg in node.messages + node.revisit_messages:
                texts.append((f"{rnd.id}.node.{node.id}.msg", msg.text))
            if node.timer_nudge:
                texts.append((f"{rnd.id}.node.{node.id}.nudge", node.timer_nudge))
            if node.outcome:
                texts.append(
                    (
                        f"{rnd.id}.node.{node.id}.outcome",
                        f"{node.outcome.explanation} {node.outcome.next_narrative or ''}",
                    )
                )
            for act in node.actions:
                texts.append(
                    (
                        f"{rnd.id}.node.{node.id}.action.{act.id}",
                        f"{act.label} {act.say or ''} {act.prompt or ''}",
                    )
                )
        for crit in rnd.rubric:
            texts.append(
                (
                    f"{rnd.id}.rubric.{crit.id}",
                    f"{crit.label} {crit.feedback_hit} {crit.feedback_miss}",
                )
            )

    leaks = [
        f"{where}: encontrou '{marker}'"
        for where, content in texts
        for marker in PYTHON_MARKERS
        if marker in content.lower()
    ]
    assert not leaks, "\n".join(leaks)


@pytest.mark.parametrize(
    "answer", ["Proponho pool_size(15) por pod", "pool_size: 15 em cada réplica"]
)
def test_pool_number_accepts_call_and_yaml_forms(answer: str) -> None:
    """Regressão: `pool_size(15)` (Go canonicalizado) e `pool_size: 15` (YAML) acertam c-pool."""
    scenario = ScenarioLoader(SCENARIOS_DIR).load_all()["natal-2026"]["python"]
    rnd = next(r for r in scenario.rounds if r.id == "r02")
    criterion = next(c for c in rnd.rubric if c.id == "c-pool")
    assert TextMatcher.match_criterion(criterion, TextMatcher.normalize(answer))

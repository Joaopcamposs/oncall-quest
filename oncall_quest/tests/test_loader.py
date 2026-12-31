"""Validação dos cenários: conteúdo inválido precisa apontar o arquivo e o problema."""

import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml

from oncall_quest.backend.services.scenario_loader import ScenarioError, ScenarioLoader

FIXTURES = Path(__file__).parent / "fixtures"


def broken(
    tmp_path: Path, mutate: Callable[[dict[str, Any]], object], name: str = "mini"
) -> ScenarioLoader:
    """Copia um cenário de fixture, aplica `mutate` na r01 e devolve um loader da cópia."""
    shutil.copytree(FIXTURES / name, tmp_path / name)
    path = tmp_path / name / "rounds" / "r01.yaml"
    data = yaml.safe_load(path.read_text())
    mutate(data)
    path.write_text(yaml.safe_dump(data, allow_unicode=True))
    return ScenarioLoader(tmp_path)


def test_valid_fixture_loads():
    s = ScenarioLoader(FIXTURES).load("mini")
    assert [r.id for r in s.rounds] == ["r01", "r02"]
    assert s.rounds[0].max_points == 8


def test_duplicate_ids(tmp_path):
    loader = broken(tmp_path, lambda r: r["artifacts"].append(dict(r["artifacts"][0])))
    with pytest.raises(ScenarioError, match="artefato duplicado 'stack'"):
        loader.load("mini")


def test_unknown_question_id(tmp_path):
    loader = broken(tmp_path, lambda r: r["rubric"][0].update(question_id="q99"))
    with pytest.raises(ScenarioError, match="question_id inexistente 'q99'"):
        loader.load("mini")


def test_unknown_required_artifact(tmp_path):
    loader = broken(tmp_path, lambda r: r["rubric"][2].update(requires_artifacts_opened=["nope"]))
    with pytest.raises(ScenarioError, match="artefato inexistente 'nope'"):
        loader.load("mini")


def test_invalid_regex(tmp_path):
    loader = broken(tmp_path, lambda r: r["rubric"][0].update(match=[["/pool(/"]]))
    with pytest.raises(ScenarioError, match="regex inválida"):
        loader.load("mini")


def test_penalty_must_be_negative(tmp_path):
    loader = broken(tmp_path, lambda r: r["rubric"][3].update(points=2))
    with pytest.raises(ScenarioError, match="pontos negativos"):
        loader.load("mini")


def test_golden_references(tmp_path):
    loader = broken(tmp_path, lambda r: r["golden_answers"][0]["expected_hits"].append("zzz"))
    with pytest.raises(ScenarioError, match="critério inexistente 'zzz'"):
        loader.load("mini")


def test_schema_error_names_file(tmp_path):
    loader = broken(tmp_path, lambda r: r.pop("title"))
    with pytest.raises(ScenarioError, match="r01.yaml"):
        loader.load("mini")


def test_duplicate_round_ids(tmp_path):
    loader = broken(tmp_path, lambda r: None)
    rounds = tmp_path / "mini" / "rounds"
    (rounds / "r02.yaml").write_text((rounds / "r01.yaml").read_text())
    with pytest.raises(ScenarioError, match="duplicado"):
        loader.load("mini")


def test_load_all_missing_dir(tmp_path):
    assert ScenarioLoader(tmp_path / "nope").load_all() == {}


def test_valid_graph_fixture_loads():
    s = ScenarioLoader(FIXTURES).load("graph")
    assert s.rounds[0].mode == "graph"


def test_graph_unreachable_node(tmp_path):
    def add_orphan(r: dict[str, Any]) -> None:
        r["nodes"].append(
            {
                "id": "n-orphan",
                "ending": "bad",
                "messages": [],
                "outcome": {"explanation": "x"},
            }
        )

    loader = broken(tmp_path, add_orphan, name="graph")
    with pytest.raises(ScenarioError, match="inalcançável"):
        loader.load("graph")


def test_graph_dead_end_node(tmp_path):
    def break_end(r: dict[str, Any]) -> None:
        r["nodes"].append(
            {
                "id": "n-loop",
                "messages": [],
                "actions": [
                    {
                        "id": "a-loop",
                        "kind": "choice",
                        "label": "Rodar",
                        "say": "oi",
                        "goto": "n-loop",
                    }
                ],
            }
        )
        r["nodes"][0]["actions"].append(
            {
                "id": "a-to-loop",
                "kind": "choice",
                "label": "Ir ao loop",
                "say": "indo",
                "goto": "n-loop",
            }
        )

    loader = broken(tmp_path, break_end, name="graph")
    with pytest.raises(ScenarioError, match="sem caminho até um fim"):
        loader.load("graph")


def test_graph_unknown_goto(tmp_path):
    def bad_goto(r: dict[str, Any]) -> None:
        r["nodes"][0]["actions"][2]["goto"] = "n-nao-existe"

    loader = broken(tmp_path, bad_goto, name="graph")
    with pytest.raises(ScenarioError, match="n-nao-existe"):
        loader.load("graph")


def test_graph_reply_without_default_route(tmp_path):
    def drop_default(r: dict[str, Any]) -> None:
        status = next(a for a in r["nodes"][0]["actions"] if a["id"] == "a-status")
        status["routes"].pop()

    loader = broken(tmp_path, drop_default, name="graph")
    with pytest.raises(ScenarioError, match="rota padrão"):
        loader.load("graph")


def test_graph_ending_with_actions(tmp_path):
    def add_action(r: dict[str, Any]) -> None:
        end_node = next(n for n in r["nodes"] if n["id"] == "n-end-good")
        end_node["actions"] = [
            {
                "id": "a-after-end",
                "kind": "choice",
                "label": "X",
                "say": "x",
                "goto": "n-start",
            }
        ]

    loader = broken(tmp_path, add_action, name="graph")
    with pytest.raises(ScenarioError, match="ending"):
        loader.load("graph")


def test_graph_ending_without_outcome(tmp_path):
    def drop_outcome(r: dict[str, Any]) -> None:
        end_node = next(n for n in r["nodes"] if n["id"] == "n-end-good")
        end_node.pop("outcome")

    loader = broken(tmp_path, drop_outcome, name="graph")
    with pytest.raises(ScenarioError, match="outcome"):
        loader.load("graph")


def test_graph_unrevealed_artifact(tmp_path):
    def unreveal(r: dict[str, Any]) -> None:
        r["nodes"][0]["actions"] = [a for a in r["nodes"][0]["actions"] if a["id"] != "a-logs"]

    loader = broken(tmp_path, unreveal, name="graph")
    with pytest.raises(ScenarioError, match="g-noise"):
        loader.load("graph")


def test_graph_golden_path_unavailable_action(tmp_path):
    def early_revert(r: dict[str, Any]) -> None:
        r["golden_paths"][0]["turns"] = [{"action": "a-revert"}]

    loader = broken(tmp_path, early_revert, name="graph")
    with pytest.raises(ScenarioError, match="indisponível"):
        loader.load("graph")


def test_node_with_only_conditional_actions_fails(tmp_path):
    def only_conditional(r: dict[str, Any]) -> None:
        wait_node = next(n for n in r["nodes"] if n["id"] == "n-wait")
        wait_node["actions"][0]["requires_opened"] = ["g-code"]

    loader = broken(tmp_path, only_conditional, name="graph")
    with pytest.raises(ScenarioError, match="incondicional"):
        loader.load("graph")


def test_node_timer_requires_nudge(tmp_path):
    def drop_nudge(r: dict[str, Any]) -> None:
        wait_node = next(n for n in r["nodes"] if n["id"] == "n-wait")
        wait_node.pop("timer_nudge")

    loader = broken(tmp_path, drop_nudge, name="graph")
    with pytest.raises(ScenarioError, match="timer_nudge"):
        loader.load("graph")


@pytest.mark.parametrize("criterion_id", ["e-open", "p-maxconn"])
def test_probe_only_allowed_on_concept(tmp_path: Path, criterion_id: str):
    def add_probe(r: dict[str, Any]) -> None:
        criterion = next(c for c in r["rubric"] if c["id"] == criterion_id)
        criterion["probe"] = "Pergunta inválida?"

    loader = broken(tmp_path, add_probe, name="graph")
    with pytest.raises(ScenarioError, match="probe"):
        loader.load("graph")

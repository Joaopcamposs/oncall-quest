"""Validação dos cenários: conteúdo inválido precisa apontar o arquivo e o problema."""

import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml

from oncall.services.scenario_loader import ScenarioError, ScenarioLoader

FIXTURES = Path(__file__).parent / "fixtures"


def broken(tmp_path: Path, mutate: Callable[[dict[str, Any]], object]) -> ScenarioLoader:
    """Copia o cenário `mini`, aplica `mutate` na rodada r01 e devolve um loader da cópia."""
    shutil.copytree(FIXTURES / "mini", tmp_path / "mini")
    path = tmp_path / "mini" / "rounds" / "r01.yaml"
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

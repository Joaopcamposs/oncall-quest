import shutil
from pathlib import Path

import pytest
import yaml

from app.loader import ScenarioError, load_all, load_scenario

FIX = Path(__file__).parent / "fixtures" / "mini"


def broken(tmp_path, mutate):
    dst = tmp_path / "mini"
    shutil.copytree(FIX, dst)
    p = dst / "rounds" / "r01.yaml"
    data = yaml.safe_load(p.read_text())
    mutate(data)
    p.write_text(yaml.safe_dump(data, allow_unicode=True))
    return dst


def test_valid_fixture_loads():
    s = load_scenario(FIX)
    assert [r.id for r in s.rounds] == ["r01", "r02"]
    assert s.rounds[0].max_points == 8


def test_duplicate_ids(tmp_path):
    d = broken(tmp_path, lambda r: r["artifacts"].append(dict(r["artifacts"][0])))
    with pytest.raises(ScenarioError, match="artefato duplicado 'stack'"):
        load_scenario(d)


def test_unknown_question_id(tmp_path):
    d = broken(tmp_path, lambda r: r["rubric"][0].update(question_id="q99"))
    with pytest.raises(ScenarioError, match="question_id inexistente 'q99'"):
        load_scenario(d)


def test_unknown_required_artifact(tmp_path):
    d = broken(tmp_path, lambda r: r["rubric"][2].update(requires_artifacts_opened=["nope"]))
    with pytest.raises(ScenarioError, match="artefato inexistente 'nope'"):
        load_scenario(d)


def test_invalid_regex(tmp_path):
    d = broken(tmp_path, lambda r: r["rubric"][0].update(match=[["/pool(/"]]))
    with pytest.raises(ScenarioError, match="regex inválida"):
        load_scenario(d)


def test_penalty_must_be_negative(tmp_path):
    d = broken(tmp_path, lambda r: r["rubric"][3].update(points=2))
    with pytest.raises(ScenarioError, match="pontos negativos"):
        load_scenario(d)


def test_golden_references(tmp_path):
    d = broken(tmp_path, lambda r: r["golden_answers"][0]["expected_hits"].append("zzz"))
    with pytest.raises(ScenarioError, match="critério inexistente 'zzz'"):
        load_scenario(d)


def test_schema_error_names_file(tmp_path):
    d = broken(tmp_path, lambda r: r.pop("title"))
    with pytest.raises(ScenarioError, match="r01.yaml"):
        load_scenario(d)


def test_duplicate_round_ids(tmp_path):
    d = broken(tmp_path, lambda r: None)
    (d / "rounds" / "r02.yaml").write_text((d / "rounds" / "r01.yaml").read_text())
    with pytest.raises(ScenarioError, match="duplicado"):
        load_scenario(d)


def test_load_all_missing_dir(tmp_path):
    assert load_all(tmp_path / "nope") == {}

"""Validação estrita dos cenários na subida da aplicação."""

from collections.abc import Mapping
from pathlib import Path

import pytest
import yaml

from oncall_review.backend.services.scenario_loader import ScenarioLoader, ScenarioLoadError


def _write_minimal_scenario(root: Path, gabarito: Mapping[str, object]) -> Path:
    folder = root / "mini-pr"
    (folder / "base").mkdir(parents=True)
    (folder / "head").mkdir(parents=True)
    (folder / "base" / "app.py").write_text("x = 1\ny = 2\n", encoding="utf-8")
    (folder / "head" / "app.py").write_text("x = 10\ny = 20\n", encoding="utf-8")
    scenario = {
        "id": "mini-pr",
        "title": "PR mínimo",
        "summary": "Resumo.",
        "difficulty": "easy",
        "estimated_minutes": 5,
        "pr": {
            "number": 1,
            "author": "dev",
            "source_branch": "feat/a",
            "target_branch": "main",
            "commits": 1,
        },
        "description": "Descrição.",
        "context": "Contexto.",
        "files": ["app.py"],
    }
    (folder / "scenario.yaml").write_text(yaml.safe_dump(scenario), encoding="utf-8")
    (folder / "gabarito.yaml").write_text(yaml.safe_dump(gabarito), encoding="utf-8")
    return folder


def _valid_gabarito() -> dict[str, list[dict[str, object]]]:
    return {
        "issues": [
            {
                "id": "bug-a",
                "title": "Bug A",
                "severity": "high",
                "weight": 60,
                "accepted_categories": ["business_logic"],
                "accepted_lines": [{"file": "app.py", "side": "new", "text": "x = 10"}],
                "explanation": "Exp A.",
                "production_impact": "Impacto A.",
                "fix": "Fix A.",
            },
            {
                "id": "bug-b",
                "title": "Bug B",
                "severity": "medium",
                "weight": 40,
                "accepted_categories": ["error_handling"],
                "accepted_lines": [{"file": "app.py", "side": "new", "text": "y = 20"}],
                "explanation": "Exp B.",
                "production_impact": "Impacto B.",
                "fix": "Fix B.",
            },
        ],
        "example_reviews": [
            {
                "name": "ok",
                "verdict": "request_changes",
                "expected_score": 100,
                "expected_grade": "S",
                "comments": [
                    {
                        "line": {"file": "app.py", "side": "new", "text": "x = 10"},
                        "category": "business_logic",
                    },
                    {
                        "line": {"file": "app.py", "side": "new", "text": "y = 20"},
                        "category": "error_handling",
                    },
                ],
            }
        ],
    }


def test_loader_accepts_valid_scenario(tmp_path):
    _write_minimal_scenario(tmp_path, _valid_gabarito())
    loaded = ScenarioLoader(tmp_path).load_all()
    assert len(loaded) == 1
    assert loaded[0].id == "mini-pr"


def test_loader_rejects_weights_not_summing_100(tmp_path):
    gab = _valid_gabarito()
    gab["issues"][0]["weight"] = 50
    _write_minimal_scenario(tmp_path, gab)
    with pytest.raises(ScenarioLoadError, match="somam 90"):
        ScenarioLoader(tmp_path).load_all()


def test_loader_rejects_overlapping_issue_lines(tmp_path):
    gab = _valid_gabarito()
    gab["issues"][1]["accepted_lines"] = [{"file": "app.py", "side": "new", "text": "x = 10"}]
    _write_minimal_scenario(tmp_path, gab)
    with pytest.raises(ScenarioLoadError, match="disputada"):
        ScenarioLoader(tmp_path).load_all()


def test_loader_rejects_missing_line_text(tmp_path):
    gab = _valid_gabarito()
    gab["issues"][0]["accepted_lines"] = [{"file": "app.py", "side": "new", "text": "nao existe"}]
    _write_minimal_scenario(tmp_path, gab)
    with pytest.raises(ScenarioLoadError, match="não encontrado"):
        ScenarioLoader(tmp_path).load_all()


def test_loader_rejects_mismatched_example_score(tmp_path):
    gab = _valid_gabarito()
    gab["example_reviews"][0]["expected_score"] = 50
    _write_minimal_scenario(tmp_path, gab)
    with pytest.raises(ScenarioLoadError, match="Exemplo 'ok'"):
        ScenarioLoader(tmp_path).load_all()


def test_loader_rejects_unknown_category(tmp_path):
    gab = _valid_gabarito()
    gab["issues"][0]["accepted_categories"] = ["inexistente"]
    _write_minimal_scenario(tmp_path, gab)
    with pytest.raises(ScenarioLoadError, match="Esquema inválido"):
        ScenarioLoader(tmp_path).load_all()


def test_loader_rejects_odd_weight(tmp_path):
    gab = _valid_gabarito()
    gab["issues"][0]["weight"] = 55
    gab["issues"][1]["weight"] = 45
    _write_minimal_scenario(tmp_path, gab)
    with pytest.raises(ScenarioLoadError, match="par"):
        ScenarioLoader(tmp_path).load_all()

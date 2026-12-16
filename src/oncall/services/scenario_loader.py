"""Scenario loader and validator: reads scenarios/<id>/ and fails loudly."""

from __future__ import annotations

import re
from pathlib import Path

import yaml
from pydantic import ValidationError

from app.models import Round, Scenario, ScenarioMeta
from app.scorer import is_regex


class ScenarioError(Exception):
    """Raised when scenario content is invalid."""


def _read_yaml(path: Path) -> dict:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as e:
        raise ScenarioError(f"{path}: YAML inválido: {e}") from e
    if not isinstance(data, dict):
        raise ScenarioError(f"{path}: esperado um mapeamento YAML na raiz")
    return data


def _parse[T](model: type[T], data: dict, path: Path) -> T:
    try:
        return model.model_validate(data)  # type: ignore[attr-defined]
    except ValidationError as e:
        raise ScenarioError(f"{path}: {e}") from e


def validate_round(r: Round, where: str) -> list[str]:
    errors: list[str] = []

    def dupes(ids: list[str], what: str) -> None:
        seen: set[str] = set()
        for i in ids:
            if i in seen:
                errors.append(f"{where}: {what} duplicado '{i}'")
            seen.add(i)

    dupes([a.id for a in r.artifacts], "artefato")
    dupes([q.id for q in r.questions], "pergunta")
    dupes([c.id for c in r.rubric], "critério")

    artifact_ids = {a.id for a in r.artifacts}
    question_ids = {q.id for q in r.questions}
    criterion_ids = {c.id for c in r.rubric}

    for c in r.rubric:
        if c.question_id not in (None, "*") and c.question_id not in question_ids:
            errors.append(
                f"{where}: critério '{c.id}' usa question_id inexistente '{c.question_id}'"
            )
        if c.kind == "evidence":
            if not c.requires_artifacts_opened:
                errors.append(f"{where}: critério evidence '{c.id}' sem requires_artifacts_opened")
            for a in c.requires_artifacts_opened:
                if a not in artifact_ids:
                    errors.append(f"{where}: critério '{c.id}' exige artefato inexistente '{a}'")
        else:
            if not c.match:
                errors.append(f"{where}: critério '{c.id}' ({c.kind}) sem match")
            for group in c.match:
                if not group:
                    errors.append(f"{where}: critério '{c.id}' tem grupo de match vazio")
                for alt in group:
                    if is_regex(alt):
                        try:
                            re.compile(alt[1:-1])
                        except re.error as e:
                            errors.append(f"{where}: critério '{c.id}' regex inválida {alt!r}: {e}")
        if c.kind == "penalty" and c.points > 0:
            errors.append(f"{where}: penalty '{c.id}' deve ter pontos negativos")
        if c.kind != "penalty" and c.points <= 0:
            errors.append(f"{where}: critério '{c.id}' deve ter pontos positivos")

    for g in r.golden_answers:
        for qid in g.answers:
            if qid not in question_ids:
                errors.append(f"{where}: golden '{g.label}' responde pergunta inexistente '{qid}'")
        for cid in g.expected_hits + g.expected_misses:
            if cid not in criterion_ids:
                errors.append(f"{where}: golden '{g.label}' cita critério inexistente '{cid}'")
        for a in g.opened_artifacts:
            if a not in artifact_ids:
                errors.append(f"{where}: golden '{g.label}' cita artefato inexistente '{a}'")
    return errors


def load_scenario(directory: Path) -> Scenario:
    meta_path = directory / "scenario.yaml"
    if not meta_path.is_file():
        raise ScenarioError(f"{directory}: scenario.yaml não encontrado")
    meta = _parse(ScenarioMeta, _read_yaml(meta_path), meta_path)
    if meta.id != directory.name:
        raise ScenarioError(f"{meta_path}: id '{meta.id}' difere do diretório '{directory.name}'")

    round_files = sorted((directory / "rounds").glob("*.y*ml"))
    if not round_files:
        raise ScenarioError(f"{directory}: nenhuma rodada em rounds/")
    rounds: list[Round] = []
    errors: list[str] = []
    for path in round_files:
        r = _parse(Round, _read_yaml(path), path)
        errors += validate_round(r, f"{meta.id}/{path.name}")
        rounds.append(r)
    rounds.sort(key=lambda r: r.order)

    seen_artifacts: set[str] = set()
    for r in rounds:
        for a in r.artifacts:
            if a.id in seen_artifacts:
                errors.append(
                    f"{meta.id}: artefato '{a.id}' repetido entre rodadas (ids são globais)"
                )
            seen_artifacts.add(a.id)

    seen_ids: set[str] = set()
    seen_orders: set[int] = set()
    for r in rounds:
        if r.id in seen_ids:
            errors.append(f"{meta.id}: id de rodada duplicado '{r.id}'")
        if r.order in seen_orders:
            errors.append(f"{meta.id}: order de rodada duplicado {r.order}")
        seen_ids.add(r.id)
        seen_orders.add(r.order)
    if errors:
        raise ScenarioError("Cenário inválido:\n  - " + "\n  - ".join(errors))
    return Scenario(meta=meta, rounds=rounds)


def load_all(root: Path) -> dict[str, Scenario]:
    scenarios: dict[str, Scenario] = {}
    if not root.is_dir():
        return scenarios
    for d in sorted(p for p in root.iterdir() if p.is_dir() and (p / "scenario.yaml").exists()):
        s = load_scenario(d)
        scenarios[s.id] = s
    return scenarios

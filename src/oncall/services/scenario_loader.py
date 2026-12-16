"""Leitura e validação dos cenários: conteúdo inválido impede a aplicação de subir."""

from pathlib import Path

import yaml
from pydantic import BaseModel, ValidationError

from oncall.domain.scenario import (
    Criterion,
    CriterionKind,
    Round,
    RoundMode,
    Scenario,
    ScenarioMeta,
)
from oncall.services.graph import GraphValidator
from oncall.services.scorer import TextMatcher


class ScenarioError(Exception):
    """Conteúdo de cenário inválido; a mensagem diz o arquivo e o que corrigir."""


class ScenarioValidator:
    """Regras puras de validação estrutural e de referências de cenários e rodadas."""

    @staticmethod
    def validate_round(round: Round, where: str) -> list[str]:
        """Confere as referências internas de uma rodada e devolve os problemas encontrados."""
        errors: list[str] = []
        errors.extend(
            ScenarioValidator._duplicate_ids([a.id for a in round.artifacts], where, "artefato")
        )
        errors.extend(
            ScenarioValidator._duplicate_ids([q.id for q in round.questions], where, "pergunta")
        )
        errors.extend(
            ScenarioValidator._duplicate_ids([c.id for c in round.rubric], where, "critério")
        )

        artifact_ids = {a.id for a in round.artifacts}
        question_ids = {q.id for q in round.questions}
        criterion_ids = {c.id for c in round.rubric}

        if round.mode == RoundMode.GRAPH:
            errors.extend(ScenarioValidator._validate_graph_rubric(round, where, artifact_ids))
            errors.extend(f"{where}: {msg}" for msg in GraphValidator.validate(round))
            return errors

        errors.extend(
            ScenarioValidator._validate_linear_round(
                round, where, artifact_ids, question_ids, criterion_ids
            )
        )
        return errors

    @staticmethod
    def validate_scenario_ids(scenario_id: str, rounds: list[Round]) -> list[str]:
        """Confere ids de artefato, de rodada e `order` únicos no cenário inteiro."""
        errors: list[str] = []
        seen_artifacts: set[str] = set()
        seen_ids: set[str] = set()
        seen_orders: set[int] = set()
        for round in rounds:
            for artifact in round.artifacts:
                if artifact.id in seen_artifacts:
                    errors.append(
                        f"{scenario_id}: artefato '{artifact.id}' repetido entre rodadas "
                        "(ids são globais)"
                    )
                seen_artifacts.add(artifact.id)
            if round.id in seen_ids:
                errors.append(f"{scenario_id}: id de rodada duplicado '{round.id}'")
            if round.order in seen_orders:
                errors.append(f"{scenario_id}: order de rodada duplicado {round.order}")
            seen_ids.add(round.id)
            seen_orders.add(round.order)
        return errors

    @staticmethod
    def _duplicate_ids(ids: list[str], where: str, what: str) -> list[str]:
        """Aponta ids repetidos dentro de uma lista da rodada."""
        errors: list[str] = []
        seen: set[str] = set()
        for item in ids:
            if item in seen:
                errors.append(f"{where}: {what} duplicado '{item}'")
            seen.add(item)
        return errors

    @staticmethod
    def _validate_graph_rubric(round: Round, where: str, artifact_ids: set[str]) -> list[str]:
        """Confere os critérios da rubrica em uma rodada no modo grafo."""
        errors: list[str] = []
        node_ids = {n.id for n in round.nodes}
        action_ids = {a.id for n in round.nodes for a in n.actions}
        for criterion in round.rubric:
            if criterion.action_id not in (None, "*") and criterion.action_id not in action_ids:
                errors.append(
                    f"{where}: critério '{criterion.id}' usa action_id inexistente "
                    f"'{criterion.action_id}'"
                )
            for nid in criterion.requires_nodes_visited:
                if nid not in node_ids:
                    errors.append(
                        f"{where}: critério '{criterion.id}' exige nó inexistente '{nid}'"
                    )
            if criterion.kind == CriterionKind.EVIDENCE:
                if not criterion.requires_artifacts_opened and not criterion.requires_nodes_visited:
                    errors.append(
                        f"{where}: critério evidence '{criterion.id}' precisa de "
                        "requires_artifacts_opened ou requires_nodes_visited"
                    )
            elif criterion.kind == CriterionKind.CONCEPT:
                if not criterion.match:
                    errors.append(
                        f"{where}: critério '{criterion.id}' ({criterion.kind}) sem match"
                    )
            elif not criterion.match and not criterion.requires_nodes_visited:
                errors.append(
                    f"{where}: penalty '{criterion.id}' precisa de match ou requires_nodes_visited"
                )
            errors.extend(
                ScenarioValidator._validate_criterion_common(criterion, where, artifact_ids)
            )
        return errors

    @staticmethod
    def _validate_linear_round(
        round: Round,
        where: str,
        artifact_ids: set[str],
        question_ids: set[str],
        criterion_ids: set[str],
    ) -> list[str]:
        """Confere `outcome`, rubrica e `golden_answers` de uma rodada linear."""
        errors: list[str] = []
        if round.outcome is None:
            errors.append(f"{where}: rodada linear precisa de outcome")

        for criterion in round.rubric:
            if (
                criterion.question_id not in (None, "*")
                and criterion.question_id not in question_ids
            ):
                errors.append(
                    f"{where}: critério '{criterion.id}' usa question_id inexistente "
                    f"'{criterion.question_id}'"
                )
            if criterion.kind == CriterionKind.EVIDENCE:
                if not criterion.requires_artifacts_opened:
                    errors.append(
                        f"{where}: critério evidence '{criterion.id}' sem requires_artifacts_opened"
                    )
            elif not criterion.match:
                errors.append(f"{where}: critério '{criterion.id}' ({criterion.kind}) sem match")
            errors.extend(
                ScenarioValidator._validate_criterion_common(criterion, where, artifact_ids)
            )

        for golden in round.golden_answers:
            for question_id in golden.answers:
                if question_id not in question_ids:
                    errors.append(
                        f"{where}: golden '{golden.label}' responde pergunta inexistente "
                        f"'{question_id}'"
                    )
            for criterion_id in golden.expected_hits + golden.expected_misses:
                if criterion_id not in criterion_ids:
                    errors.append(
                        f"{where}: golden '{golden.label}' cita critério inexistente "
                        f"'{criterion_id}'"
                    )
            for artifact in golden.opened_artifacts:
                if artifact not in artifact_ids:
                    errors.append(
                        f"{where}: golden '{golden.label}' cita artefato inexistente '{artifact}'"
                    )
        return errors

    @staticmethod
    def _validate_criterion_common(
        criterion: Criterion, where: str, artifact_ids: set[str]
    ) -> list[str]:
        """Regras de rubrica compartilhadas entre os modos linear e grafo."""
        errors: list[str] = []
        for artifact in criterion.requires_artifacts_opened:
            if artifact not in artifact_ids:
                errors.append(
                    f"{where}: critério '{criterion.id}' exige artefato inexistente '{artifact}'"
                )
        if criterion.match:
            errors.extend(
                f"{where}: {msg}"
                for msg in TextMatcher.validate_match_groups(
                    criterion.match, f"critério '{criterion.id}'"
                )
            )
        if criterion.kind == CriterionKind.PENALTY and criterion.points > 0:
            errors.append(f"{where}: penalty '{criterion.id}' deve ter pontos negativos")
        if criterion.kind != CriterionKind.PENALTY and criterion.points <= 0:
            errors.append(f"{where}: critério '{criterion.id}' deve ter pontos positivos")
        return errors


class ScenarioLoader:
    """Lê `<root>/<id>/scenario.yaml` e `rounds/*.yaml` e entrega cenários validados."""

    def __init__(self, root: Path) -> None:
        """Guarda a pasta dos cenários, relativa ao diretório de execução."""
        self.root = root

    def load_all(self) -> dict[str, Scenario]:
        """Carrega todos os cenários da pasta; pasta inexistente significa nenhum cenário."""
        if not self.root.is_dir():
            return {}
        directories = sorted(
            p for p in self.root.iterdir() if p.is_dir() and (p / "scenario.yaml").exists()
        )
        scenarios = [self.load(d.name) for d in directories]
        return {s.id: s for s in scenarios}

    def load(self, name: str) -> Scenario:
        """Carrega e valida um cenário; qualquer problema vira `ScenarioError`."""
        directory = self.root / name
        meta_path = directory / "scenario.yaml"
        if not meta_path.is_file():
            raise ScenarioError(f"{directory}: scenario.yaml não encontrado")
        meta = self._parse(ScenarioMeta, self._read_yaml(meta_path), meta_path)
        if meta.id != directory.name:
            raise ScenarioError(
                f"{meta_path}: id '{meta.id}' difere do diretório '{directory.name}'"
            )

        round_files = sorted((directory / "rounds").glob("*.y*ml"))
        if not round_files:
            raise ScenarioError(f"{directory}: nenhuma rodada em rounds/")
        rounds: list[Round] = []
        errors: list[str] = []
        for path in round_files:
            round = self._parse(Round, self._read_yaml(path), path)
            errors += ScenarioValidator.validate_round(round, f"{meta.id}/{path.name}")
            rounds.append(round)
        rounds.sort(key=lambda r: r.order)
        errors += ScenarioValidator.validate_scenario_ids(meta.id, rounds)
        if errors:
            raise ScenarioError("Cenário inválido:\n  - " + "\n  - ".join(errors))
        return Scenario(meta=meta, rounds=rounds)

    @staticmethod
    def _read_yaml(path: Path) -> dict[str, object]:
        """Lê um YAML cuja raiz precisa ser um mapeamento."""
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            raise ScenarioError(f"{path}: YAML inválido: {exc}") from exc
        if not isinstance(data, dict):
            raise ScenarioError(f"{path}: esperado um mapeamento YAML na raiz")
        return data

    @staticmethod
    def _parse[T: BaseModel](model: type[T], data: dict[str, object], path: Path) -> T:
        """Valida o conteúdo contra o modelo, apontando o arquivo no erro."""
        try:
            return model.model_validate(data)
        except ValidationError as exc:
            raise ScenarioError(f"{path}: {exc}") from exc

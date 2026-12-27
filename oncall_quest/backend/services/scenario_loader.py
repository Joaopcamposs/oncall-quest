"""Leitura e validação dos cenários: conteúdo inválido impede a aplicação de subir."""

import hashlib
import json
from pathlib import Path

import yaml
from pydantic import BaseModel, ValidationError

from oncall_quest.backend.domain.scenario import (
    SUPPORTED_LANGUAGES,
    Criterion,
    CriterionKind,
    Round,
    RoundMode,
    Scenario,
    ScenarioMeta,
    Stack,
    StackRoundOverlay,
    TermAlias,
)
from oncall_quest.backend.services.graph import GraphValidator
from oncall_quest.backend.services.scorer import TextMatcher
from oncall_quest.backend.services.stacks import StackMerger


class ScenarioError(Exception):
    """Conteúdo de cenário inválido; a mensagem diz o arquivo e o que corrigir."""


class ScenarioValidator:
    """Regras puras de validação estrutural e de referências de cenários e rodadas."""

    @staticmethod
    def validate_round(round: Round, where: str, terms: list[TermAlias] | None = None) -> list[str]:
        """Confere as referências internas de uma rodada e devolve os problemas encontrados."""
        errors: list[str] = []
        errors.extend(
            ScenarioValidator._duplicate_ids([a.id for a in round.artifacts], where, "artefato")
        )
        for artifact in round.artifacts:
            if artifact.language is not None and artifact.language not in SUPPORTED_LANGUAGES:
                errors.append(
                    f"{where}: artefato '{artifact.id}' usa language não suportada "
                    f"'{artifact.language}'"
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
            errors.extend(f"{where}: {msg}" for msg in GraphValidator.validate(round, terms))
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
        for alt_groups in criterion.match_extra:
            errors.extend(
                f"{where}: {msg}"
                for msg in TextMatcher.validate_match_groups(
                    alt_groups, f"critério '{criterion.id}' (match_extra)"
                )
            )
        if criterion.kind == CriterionKind.PENALTY and criterion.points > 0:
            errors.append(f"{where}: penalty '{criterion.id}' deve ter pontos negativos")
        if criterion.kind != CriterionKind.PENALTY and criterion.points <= 0:
            errors.append(f"{where}: critério '{criterion.id}' deve ter pontos positivos")
        if criterion.probe is not None and criterion.kind != CriterionKind.CONCEPT:
            errors.append(
                f"{where}: critério '{criterion.id}' usa probe, que só é permitido em concept"
            )
        return errors


class ScenarioLoader:
    """Lê `<root>/<id>/scenario.yaml` e `rounds/*.yaml` e entrega cenários validados."""

    def __init__(self, root: Path) -> None:
        """Guarda a pasta dos cenários, relativa ao diretório de execução."""
        self.root = root

    def load_all(self) -> dict[str, dict[str, Scenario]]:
        """Carrega todos os cenários por id e stack; o primeiro item de cada um é a padrão."""
        if not self.root.is_dir():
            return {}
        directories = sorted(
            p for p in self.root.iterdir() if p.is_dir() and (p / "scenario.yaml").exists()
        )
        return {d.name: self.load_stacks(d.name) for d in directories}

    def load(self, name: str) -> Scenario:
        """Carrega e valida a stack padrão de um cenário."""
        return next(iter(self.load_stacks(name).values()))

    def load_stacks(self, name: str) -> dict[str, Scenario]:
        """Carrega e valida todas as stacks de um cenário; erros viram `ScenarioError`."""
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
        round_pairs: list[tuple[str, Round]] = []
        errors: list[str] = []
        for path in round_files:
            round = self._parse(Round, self._read_yaml(path), path)
            errors += ScenarioValidator.validate_round(round, f"{meta.id}/{path.name}")
            round_pairs.append((path.name, round))
        round_pairs.sort(key=lambda pair: pair[1].order)
        rounds = [r for _, r in round_pairs]
        errors += ScenarioValidator.validate_scenario_ids(meta.id, rounds)
        if errors:
            raise ScenarioError("Cenário inválido:\n  - " + "\n  - ".join(errors))

        stacks_dir = directory / "stacks"
        if not stacks_dir.is_dir():
            player_role = next((c.role for c in meta.characters if c.id == "voce"), "")
            default_stack = Stack(
                id="python",
                order=0,
                label="Python · FastAPI",
                player_role=player_role,
            )
            return {
                default_stack.id: Scenario(
                    meta=meta,
                    rounds=rounds,
                    stack=default_stack,
                    stacks=[default_stack],
                    round_versions=self._round_versions(default_stack.id, rounds),
                )
            }

        ordered_stacks = self._load_stack_defs(stacks_dir, meta.id)
        all_stacks = [s for s, _ in ordered_stacks]
        default_stack = all_stacks[0]

        if any(r.mode == RoundMode.LINEAR for r in rounds) and len(ordered_stacks) > 1:
            raise ScenarioError(f"{meta.id}: cenário com rodada linear só pode ter a stack padrão")

        result: dict[str, Scenario] = {}
        for stack, stack_dir in ordered_stacks:
            merged_meta = StackMerger.merge_meta(meta, stack)
            if stack.id == default_stack.id:
                merged_rounds = rounds
            else:
                merged_rounds, stack_errors = self._load_overlay_rounds(
                    meta.id, stack, stack_dir, round_pairs
                )
                errors.extend(stack_errors)
            result[stack.id] = Scenario(
                meta=merged_meta,
                rounds=merged_rounds,
                stack=stack,
                stacks=all_stacks,
                round_versions=self._round_versions(stack.id, merged_rounds),
            )
        if errors:
            raise ScenarioError("Cenário inválido:\n  - " + "\n  - ".join(errors))
        return result

    def _load_stack_defs(self, stacks_dir: Path, scenario_id: str) -> list[tuple[Stack, Path]]:
        """Lê e ordena os `stacks/*/stack.yaml` de um cenário."""
        stack_dirs = sorted(
            p for p in stacks_dir.iterdir() if p.is_dir() and (p / "stack.yaml").is_file()
        )
        if not stack_dirs:
            raise ScenarioError(f"{stacks_dir}: nenhum stack.yaml encontrado")
        parsed: list[tuple[Stack, Path]] = []
        seen_orders: set[int] = set()
        for sdir in stack_dirs:
            spath = sdir / "stack.yaml"
            stack = self._parse(Stack, self._read_yaml(spath), spath)
            if stack.id != sdir.name:
                raise ScenarioError(f"{spath}: id '{stack.id}' difere da pasta '{sdir.name}'")
            if stack.order in seen_orders:
                raise ScenarioError(f"{scenario_id}: order de stack duplicado {stack.order}")
            seen_orders.add(stack.order)
            parsed.append((stack, sdir))
        parsed.sort(key=lambda item: item[0].order)
        return parsed

    def _load_overlay_rounds(
        self,
        scenario_id: str,
        stack: Stack,
        stack_dir: Path,
        base_pairs: list[tuple[str, Round]],
    ) -> tuple[list[Round], list[str]]:
        """Carrega, mescla e valida os overlays de rodada de uma stack não padrão."""
        errors: list[str] = []
        merged_rounds: list[Round] = []
        ov_dir = stack_dir / "rounds"
        expected_names = {fname for fname, _ in base_pairs}
        if ov_dir.is_dir():
            for extra_file in sorted(ov_dir.glob("*.y*ml")):
                if extra_file.name not in expected_names:
                    errors.append(
                        f"{scenario_id}/stacks/{stack.id}: overlay sem rodada base "
                        f"'{extra_file.name}'"
                    )
        for fname, base_round in base_pairs:
            ov_path = ov_dir / fname
            if not ov_path.is_file():
                errors.append(f"{scenario_id}/stacks/{stack.id}: overlay ausente para '{fname}'")
                continue
            overlay = self._parse(StackRoundOverlay, self._read_yaml(ov_path), ov_path)
            if not overlay.golden_paths:
                errors.append(f"{ov_path}: overlay precisa de golden_paths")
            where = f"{scenario_id}/stacks/{stack.id}/{fname}"
            merged, merge_errors = StackMerger.merge_round(base_round, overlay, where)
            errors.extend(merge_errors)
            errors.extend(ScenarioValidator.validate_round(merged, where, terms=stack.terms))
            merged_rounds.append(merged)
        return merged_rounds, errors

    @staticmethod
    def _round_versions(stack_id: str, rounds: list[Round]) -> dict[str, str]:
        """Calcula um hash curto e estável do conteúdo de cada rodada na stack."""
        versions: dict[str, str] = {}
        for round in rounds:
            payload = json.dumps(
                {"stack": stack_id, "round": round.model_dump(mode="json")},
                sort_keys=True,
                ensure_ascii=False,
            )
            versions[round.id] = hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]
        return versions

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

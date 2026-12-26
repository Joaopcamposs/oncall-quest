"""Carregamento e validação dos cenários e gabaritos a partir do diretório de dados."""

from pathlib import Path

import yaml

from oncall_arch.backend.domain.scenario import GabaritoDef, LoadedScenario, ScenarioDef
from oncall_arch.backend.services.engine import SimulationEngine


class ScenarioLoadError(ValueError):
    """Falha ao ler ou validar um cenário na inicialização."""


class ScenarioLoader:
    """Lê todos os cenários válidos de uma pasta; erro em qualquer arquivo impede a subida."""

    @staticmethod
    def _load_yaml(path: Path) -> dict[str, object]:
        """Carrega um arquivo YAML exigindo mapeamento na raiz."""
        if not path.is_file():
            raise ScenarioLoadError(f"Arquivo obrigatório ausente: {path}")
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ScenarioLoadError(f"YAML inválido (esperado objeto na raiz): {path}")
        return raw

    @staticmethod
    def _validate_gabarito(scenario: ScenarioDef, gabarito: GabaritoDef) -> None:
        """Confere ids do gabarito e que os caminhos de exemplo respeitam regras do jogo."""
        if gabarito.scenario_id != scenario.id:
            raise ScenarioLoadError(
                f"gabarito.yaml tem scenario_id '{gabarito.scenario_id}', esperado '{scenario.id}'."
            )
        round_ids = {r.id for r in scenario.rounds}
        decision_ids = {d.id for d in scenario.decisions}
        for dec_id in gabarito.structural_decision_ids:
            if dec_id not in decision_ids:
                raise ScenarioLoadError(
                    f"gabarito de '{scenario.id}': decisão estrutural '{dec_id}' inexistente."
                )
        for item in gabarito.justified_mandatory_options:
            try:
                scenario.option_for(item.decision_id, item.option_id)
            except KeyError as exc:
                raise ScenarioLoadError(
                    f"gabarito de '{scenario.id}': justificativa aponta para opção inválida."
                ) from exc
        for comment in gabarito.tradeoff_comments:
            if comment.round_id not in round_ids:
                raise ScenarioLoadError(
                    f"gabarito de '{scenario.id}': comentário cita rodada '{comment.round_id}' "
                    "inexistente."
                )
            if comment.decision_id not in decision_ids:
                raise ScenarioLoadError(
                    f"gabarito de '{scenario.id}': comentário cita decisão "
                    f"'{comment.decision_id}' inexistente."
                )
            if comment.option_id is not None:
                try:
                    scenario.option_for(comment.decision_id, comment.option_id)
                except KeyError as exc:
                    raise ScenarioLoadError(
                        f"gabarito de '{scenario.id}': comentário cita opção inválida."
                    ) from exc

        for path in gabarito.example_paths:
            if len(path.choices_by_round) != len(scenario.rounds):
                raise ScenarioLoadError(
                    f"gabarito de '{scenario.id}', caminho '{path.id}': esperado "
                    f"{len(scenario.rounds)} rodadas, recebeu {len(path.choices_by_round)}."
                )
            cur_choices = scenario.initial_choices()
            cur_locks = scenario.initial_locks()
            cur_commitments: dict[str, float] = {}
            cash = 0.0
            for rnd, chosen in zip(scenario.rounds, path.choices_by_round, strict=True):
                cur_choices, cur_locks, cur_commitments, _ = SimulationEngine.advance_round_state(
                    scenario, rnd.number, cur_choices, cur_locks, cur_commitments
                )
                quote = SimulationEngine.quote(
                    scenario=scenario,
                    round_def=rnd,
                    current_choices=cur_choices,
                    current_locks=cur_locks,
                    cash_balance=cash,
                    proposed_choices=chosen,
                    current_commitments=cur_commitments,
                )
                if not quote.is_valid:
                    raise ScenarioLoadError(
                        f"gabarito de '{scenario.id}', caminho '{path.id}', rodada {rnd.number} "
                        f"inválida: {quote.violations}"
                    )
                sim = SimulationEngine.simulate(
                    scenario=scenario,
                    round_def=rnd,
                    choices=chosen,
                    current_choices=cur_choices,
                    current_locks=cur_locks,
                    cash_balance_before=cash,
                    current_commitments=cur_commitments,
                )
                cur_choices = chosen
                cur_locks = sim.new_locks
                cur_commitments = sim.new_commitments
                cash = sim.cash_balance_after

    @staticmethod
    def load_all(scenarios_dir: Path) -> dict[str, LoadedScenario]:
        """Carrega todos os subdiretórios com `scenario.yaml` e `gabarito.yaml`."""
        if not scenarios_dir.is_dir():
            raise ScenarioLoadError(f"Diretório de cenários não encontrado: {scenarios_dir}")
        loaded: dict[str, LoadedScenario] = {}
        for entry in sorted(scenarios_dir.iterdir()):
            if not entry.is_dir() or entry.name.startswith("."):
                continue
            scenario_raw = ScenarioLoader._load_yaml(entry / "scenario.yaml")
            gabarito_raw = ScenarioLoader._load_yaml(entry / "gabarito.yaml")
            scenario = ScenarioDef.model_validate(scenario_raw)
            gabarito = GabaritoDef.model_validate(gabarito_raw)
            if scenario.id in loaded:
                raise ScenarioLoadError(f"Cenário duplicado: '{scenario.id}'.")
            ScenarioLoader._validate_gabarito(scenario, gabarito)
            loaded[scenario.id] = LoadedScenario(scenario=scenario, gabarito=gabarito)
        return loaded

"""Carregamento e validação dos cenários, marcadores de texto e gabaritos na subida."""

import re
from pathlib import Path

import yaml

from oncall_arch.backend.domain.scenario import (
    GabaritoDef,
    LoadedScenario,
    RequirementDef,
    RequirementKind,
    RoundDef,
    ScenarioDef,
)
from oncall_arch.backend.services.engine import (
    ContractCommitment,
    NumberFormatter,
    SimulationEngine,
)

_MANUAL_CURRENCY = re.compile(r"R\$\s*[\d.]")
_MANUAL_RPS = re.compile(r"\d[\d.,]*\s*/s\b")
_MANUAL_PERCENT = re.compile(r"\d[\d.,]*\s*%")
_MANUAL_MS = re.compile(r"\d[\d.,]*\s*ms\b")
_STAGE_AVAIL_PCT = re.compile(r"\b9\d,\d{2}%")
_TEMPLATE_VAR = re.compile(r"\{([a-z0-9_]+)\}")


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
    def _reject_manual_numbers(scenario: ScenarioDef) -> None:
        """Recusa moeda, pedidos/s, % ou ms digitados à mão em textos de rodada."""
        for rnd in scenario.rounds:
            fields = [
                ("title", rnd.title),
                ("briefing", rnd.briefing),
                ("change_summary", rnd.change_summary),
            ]
            for field_name, text in fields:
                if _MANUAL_CURRENCY.search(text):
                    raise ScenarioLoadError(
                        f"Cenário '{scenario.id}', rodada {rnd.number} ({field_name}): "
                        "use {orcamento} ou {orcamento_anterior} em vez de 'R$' manual."
                    )
                if _MANUAL_RPS.search(text):
                    raise ScenarioLoadError(
                        f"Cenário '{scenario.id}', rodada {rnd.number} ({field_name}): "
                        "use {carga_<fluxo>} em vez de '/s' manual."
                    )
                if _MANUAL_PERCENT.search(text):
                    raise ScenarioLoadError(
                        f"Cenário '{scenario.id}', rodada {rnd.number} ({field_name}): "
                        "use {pct_<regiao>}, {variacao_orcamento} ou {meta_disp} "
                        "em vez de '%' manual."
                    )
                if _MANUAL_MS.search(text):
                    raise ScenarioLoadError(
                        f"Cenário '{scenario.id}', rodada {rnd.number} ({field_name}): "
                        "use {rtt_<regiao>} ou {meta_lat_<fluxo>} em vez de 'ms' manual."
                    )

    @staticmethod
    def _render_template(text: str, values: dict[str, str], context: str) -> str:
        """Substitui marcadores `{chave}` exigindo que todos existam nos dados da rodada."""

        def replace(match: re.Match[str]) -> str:
            """Devolve o valor formatado do marcador ou falha com mensagem clara."""
            key = match.group(1)
            if key not in values:
                raise ScenarioLoadError(f"Marcador desconhecido '{{{key}}}' em {context}.")
            return values[key]

        return _TEMPLATE_VAR.sub(replace, text)

    @staticmethod
    def _validate_stage_availability_notes(scenario: ScenarioDef) -> None:
        """Confere se percentuais de disponibilidade escritos em `note` batem com o cálculo."""
        for dec in scenario.decisions:
            for opt in dec.options:
                for st in opt.stages:
                    if st.passthrough or not st.note:
                        continue
                    matches = _STAGE_AVAIL_PCT.findall(st.note)
                    if not matches:
                        continue
                    effective = 1.0 - (1.0 - st.availability) ** st.replicas
                    expected = NumberFormatter.availability(effective)
                    for found in matches:
                        if found != expected:
                            raise ScenarioLoadError(
                                f"Cenário '{scenario.id}', opção '{dec.id}.{opt.id}': "
                                f"nota informa '{found}', mas o cálculo dá '{expected}'."
                            )

    @staticmethod
    def _format_scenario_texts(scenario: ScenarioDef) -> ScenarioDef:
        """Preenche marcadores numéricos nas rodadas a partir dos dados reais do YAML."""
        ScenarioLoader._reject_manual_numbers(scenario)
        ScenarioLoader._validate_stage_availability_notes(scenario)
        formatted_rounds: list[RoundDef] = []
        prev_budget = scenario.rounds[0].budget_monthly

        for rnd in scenario.rounds:
            pct_diff = (
                round(abs(rnd.budget_monthly - prev_budget) / prev_budget * 100)
                if prev_budget > 0
                else 0
            )
            values: dict[str, str] = {
                "orcamento": NumberFormatter.currency(rnd.budget_monthly, scenario.currency),
                "orcamento_anterior": NumberFormatter.currency(prev_budget, scenario.currency),
                "variacao_orcamento": f"{pct_diff}%",
                "limite_esforco": str(rnd.effort_limit),
                "nivel_dados": str(rnd.data_level),
            }
            for flow_id, rps in rnd.flows_rps.items():
                values[f"carga_{flow_id}"] = f"{round(rps):,}".replace(",", ".") + "/s"
            for rl in rnd.regions:
                values[f"pct_{rl.region_id}"] = f"{round(rl.traffic_share * 100)}%"
                values[f"rtt_{rl.region_id}"] = f"{round(rl.rtt_ms)} ms"
            for req in rnd.requirements:
                if req.target is None:
                    continue
                if req.kind == RequirementKind.AVAILABILITY_MIN:
                    formatted = NumberFormatter.percent(req.target, 2)
                    values["meta_disp"] = formatted
                    values[f"meta_{req.id}"] = formatted
                elif req.kind == RequirementKind.LATENCY_MAX and req.flow_id is not None:
                    formatted = NumberFormatter.latency(req.target)
                    values[f"meta_{req.id}"] = formatted
                    if req.region_id is not None:
                        values[f"meta_lat_{req.flow_id}_{req.region_id}"] = formatted
                    else:
                        values[f"meta_lat_{req.flow_id}"] = formatted
                elif req.kind == RequirementKind.ERROR_RATE_MAX:
                    values[f"meta_{req.id}"] = NumberFormatter.percent(req.target, 1)
                elif req.kind == RequirementKind.COST_MAX:
                    values[f"meta_{req.id}"] = NumberFormatter.currency(
                        req.target, scenario.currency
                    )

            ctx = f"{scenario.id} R{rnd.number}"
            safe_reqs: list[RequirementDef] = []
            for req in rnd.requirements:
                data = req.model_dump()
                data["description"] = ScenarioLoader._render_template(
                    req.description, values, f"{ctx} req {req.id}"
                )
                safe_reqs.append(RequirementDef.model_validate(data))
            rnd_data = rnd.model_dump()
            rnd_data["title"] = ScenarioLoader._render_template(rnd.title, values, f"{ctx} title")
            rnd_data["briefing"] = ScenarioLoader._render_template(
                rnd.briefing, values, f"{ctx} briefing"
            )
            rnd_data["change_summary"] = ScenarioLoader._render_template(
                rnd.change_summary, values, f"{ctx} change_summary"
            )
            rnd_data["requirements"] = [r.model_dump() for r in safe_reqs]
            formatted_rounds.append(RoundDef.model_validate(rnd_data))
            prev_budget = rnd.budget_monthly

        sc_data = scenario.model_dump()
        sc_data["rounds"] = [r.model_dump() for r in formatted_rounds]
        return ScenarioDef.model_validate(sc_data)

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
            cur_commitments: dict[str, ContractCommitment] = {}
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
            scenario = ScenarioLoader._format_scenario_texts(
                ScenarioDef.model_validate(scenario_raw)
            )
            gabarito = GabaritoDef.model_validate(gabarito_raw)
            if scenario.id in loaded:
                raise ScenarioLoadError(f"Cenário duplicado: '{scenario.id}'.")
            ScenarioLoader._validate_gabarito(scenario, gabarito)
            loaded[scenario.id] = LoadedScenario(scenario=scenario, gabarito=gabarito)
        return loaded

"""Motor puro de simulação, orçamento, nota e comparação de vizinhas do OnCall Arch."""

from dataclasses import dataclass

from oncall_arch.backend.domain.scenario import (
    GabaritoDef,
    Grade,
    OptionDef,
    RequirementDef,
    RequirementKind,
    RoundDef,
    ScenarioDef,
    StageSpec,
)

# Piso mínimo realista de ida e volta de rede (ms) mesmo com servidor local ou borda.
MIN_RTT_MS = 15.0


@dataclass(frozen=True, slots=True)
class EffortItem:
    """Parcela de esforço de uma decisão alterada em relação ao estado atual."""

    decision_id: str
    decision_title: str
    from_option_id: str
    from_option_label: str
    to_option_id: str
    to_option_label: str
    base_effort: int
    data_extra: int
    total_effort: int


@dataclass(frozen=True, slots=True)
class StageLoadPreview:
    """Carga, capacidade e utilização ao vivo de uma etapa (sem tempo nem disponibilidade)."""

    flow_id: str
    flow_label: str
    component_id: str
    component_label: str
    passthrough: bool
    load_in_rps: float
    capacity_rps: float | None
    utilization: float
    absorb_fraction: float
    dropped_rps: float
    saturated: bool


@dataclass(frozen=True, slots=True)
class QuoteResult:
    """Orçamento e carga/uso antes de submeter (sem tempo, disponibilidade nem nota)."""

    base_cost: float
    discount_amount: float
    calculated_cost: float
    committed_floor: float
    monthly_cost: float
    cost_multiplier: float
    budget_monthly: float
    cash_balance: float
    applied_cash: float
    cash_cap_amount: float
    effective_budget: float
    effort_used: int
    effort_limit: int
    effort_breakdown: list[EffortItem]
    stage_loads: list[StageLoadPreview]
    violations: list[str]
    is_valid: bool


@dataclass(frozen=True, slots=True)
class StageMetric:
    """Métrica calculada de uma etapa em um fluxo específico."""

    component_id: str
    component_label: str
    flow_id: str
    passthrough: bool
    load_in_rps: float
    capacity_rps: float | None
    utilization: float
    base_latency_ms: float
    stage_latency_ms: float
    absorb_fraction: float
    dropped_rps: float
    saturated: bool
    stage_availability: float
    replicas: int


@dataclass(frozen=True, slots=True)
class FlowResult:
    """Resultado consolidado de um fluxo de tráfego numa rodada."""

    flow_id: str
    flow_label: str
    initial_rps: float
    dropped_rps: float
    error_rate: float
    stage_latency_ms: float
    region_rtt_ms: dict[str, float]
    region_latency_ms: dict[str, float]
    weighted_latency_ms: float
    stages: list[StageMetric]


@dataclass(frozen=True, slots=True)
class RequirementResult:
    """Avaliação detalhada de um requisito da rodada."""

    id: str
    kind: RequirementKind
    label: str
    description: str
    weight: float
    earned_points: float
    ratio: float
    met: bool
    eliminatory_cap: float | None
    eliminatory_triggered: bool
    target_display: str
    actual_display: str
    actual_value: float | None
    target_value: float | None
    unit: str


@dataclass(frozen=True, slots=True)
class BottleneckInfo:
    """Etapa que mais pressionou o sistema nesta rodada."""

    component_id: str
    component_label: str
    flow_id: str
    flow_label: str
    utilization: float
    stage_latency_ms: float
    dropped_rps: float
    saturated: bool


@dataclass(frozen=True, slots=True)
class RoundSimulation:
    """Saída completa da simulação de uma rodada."""

    round_number: int
    round_id: str
    round_title: str
    raw_score: float
    score: float
    capped_by: str | None
    grade: Grade
    calculated_cost: float
    committed_floor: float
    monthly_cost: float
    budget_monthly: float
    cash_balance_before: float
    applied_cash: float
    cash_cap_amount: float
    cash_delta: float
    cash_balance_after: float
    effective_budget: float
    effort_used: int
    effort_limit: int
    infra_availability: float
    saturation_error_rate: float
    effective_availability: float
    flows: dict[str, FlowResult]
    region_rtt_ms: dict[str, float]
    requirements: list[RequirementResult]
    bottleneck: BottleneckInfo | None
    active_tags: list[str]
    new_locks: dict[str, int]
    new_commitments: dict[str, float]


@dataclass(frozen=True, slots=True)
class TradeoffResult:
    """Comparação real da proposta submetida com uma vizinha válida de uma decisão."""

    available: bool
    has_better_neighbor: bool
    headline: str
    summary: str
    decision_id: str | None = None
    decision_title: str | None = None
    from_option_id: str | None = None
    from_option_label: str | None = None
    to_option_id: str | None = None
    to_option_label: str | None = None
    score_from: float | None = None
    score_to: float | None = None
    score_delta: float | None = None
    cost_from: float | None = None
    cost_to: float | None = None
    cost_delta: float | None = None
    latency_flow_label: str | None = None
    latency_from_ms: float | None = None
    latency_to_ms: float | None = None
    latency_delta_ms: float | None = None
    availability_from: float | None = None
    availability_to: float | None = None
    effort_used: int | None = None
    editorial_comment: str | None = None


class GradeScale:
    """Faixas de nota do jogo definidas em DESIGN.md."""

    @staticmethod
    def from_score(score: float) -> Grade:
        """Converte uma pontuação de 0 a 100 em faixa S, A, B ou C."""
        if score >= 90.0:
            return Grade.S
        if score >= 75.0:
            return Grade.A
        if score >= 55.0:
            return Grade.B
        return Grade.C


class NumberFormatter:
    """Formatação em português brasileiro para metas e valores obtidos."""

    @staticmethod
    def currency(value: float, symbol: str = "R$") -> str:
        """Formata valor monetário inteiro com separador de milhar brasileiro."""
        rounded = round(value)
        formatted = f"{abs(rounded):,}".replace(",", ".")
        sign = "-" if rounded < 0 else ""
        return f"{sign}{symbol} {formatted}"

    @staticmethod
    def latency(value_ms: float) -> str:
        """Formata tempo de resposta em milissegundos."""
        return f"{round(value_ms):,} ms".replace(",", ".")

    @staticmethod
    def percent(ratio: float, decimals: int = 2) -> str:
        """Formata fração [0, 1] em percentual com vírgula decimal."""
        return f"{ratio * 100:.{decimals}f}%".replace(".", ",")

    @staticmethod
    def availability(ratio: float) -> str:
        """Formata disponibilidade sem arredondar valores abaixo de 100% para '100,00%'."""
        if ratio < 1.0 and ratio >= 0.99995:
            return "99,99%"
        return NumberFormatter.percent(ratio, 2)


class SimulationEngine:
    """Cálculo determinístico de custo, contratos, esforço, carga, tempo, disponibilidade e nota."""

    @staticmethod
    def option_map(scenario: ScenarioDef, choices: dict[str, str]) -> dict[str, OptionDef]:
        """Resolve o mapa `decision_id -> OptionDef` garantindo completude das escolhas."""
        resolved: dict[str, OptionDef] = {}
        for dec in scenario.decisions:
            opt_id = choices.get(dec.id)
            if opt_id is None:
                raise ValueError(f"Escolha ausente para a decisão '{dec.id}'.")
            resolved[dec.id] = scenario.option_for(dec.id, opt_id)
        return resolved

    @staticmethod
    def compute_applied_cash(round_def: RoundDef, cash_balance: float) -> tuple[float, float]:
        """Devolve `(saldo_aplicado, teto_positivo)` respeitando limite de uso positivo."""
        cap = round(round_def.budget_monthly * round_def.cash_carryover_cap_ratio, 0)
        if not round_def.use_cash_balance:
            return 0.0, cap
        if cash_balance > 0:
            return round(min(cash_balance, cap), 0), cap
        return round(cash_balance, 0), cap

    @staticmethod
    def advance_round_state(
        scenario: ScenarioDef,
        next_round_number: int,
        prev_choices: dict[str, str],
        prev_locks: dict[str, int],
        prev_commitments: dict[str, float],
    ) -> tuple[dict[str, str], dict[str, int], dict[str, float], list[str]]:
        """Aplica expiração automática de contratos ao abrir a próxima rodada."""
        choices = dict(prev_choices)
        active_locks: dict[str, int] = {}
        active_commitments: dict[str, float] = {}
        notices: list[str] = []

        for dec in scenario.decisions:
            locked_through = prev_locks.get(dec.id, 0)
            if locked_through >= next_round_number:
                active_locks[dec.id] = locked_through
                if dec.id in prev_commitments:
                    active_commitments[dec.id] = prev_commitments[dec.id]
            elif locked_through > 0:
                cur_opt = scenario.option_for(dec.id, choices[dec.id])
                if cur_opt.auto_revert_to_initial and cur_opt.id != dec.initial_option_id:
                    init_opt = scenario.option_for(dec.id, dec.initial_option_id)
                    choices[dec.id] = init_opt.id
                    notices.append(
                        f"O contrato '{cur_opt.label}' em '{dec.title}' encerrou ao fim da "
                        f"rodada {locked_through} e voltou para '{init_opt.label}'. "
                        "Renovar exige esforço."
                    )
        return choices, active_locks, active_commitments, notices

    @staticmethod
    def compute_cost(
        scenario: ScenarioDef,
        choices: dict[str, str],
        commitments: dict[str, float] | None = None,
    ) -> tuple[float, float, float, float, float]:
        """Devolve `(base_cost, discount_amount, calculated_cost, committed_floor, billed_cost)`."""
        selected = SimulationEngine.option_map(scenario, choices)
        discountable = 0.0
        fixed = 0.0
        multiplier = 1.0
        for opt in selected.values():
            if opt.discountable:
                discountable += opt.monthly_cost
            else:
                fixed += opt.monthly_cost
            multiplier *= opt.cost_multiplier
        base_cost = round(discountable + fixed, 0)
        calculated_cost = round(discountable * multiplier + fixed, 0)
        committed_floor = round(max((commitments or {}).values(), default=0.0), 0)
        billed_cost = max(calculated_cost, committed_floor)
        discount_amount = round(base_cost - calculated_cost, 0)
        return base_cost, discount_amount, calculated_cost, committed_floor, billed_cost

    @staticmethod
    def compute_multiplier(scenario: ScenarioDef, choices: dict[str, str]) -> float:
        """Retorna o multiplicador combinado de cobrança."""
        selected = SimulationEngine.option_map(scenario, choices)
        multiplier = 1.0
        for opt in selected.values():
            multiplier *= opt.cost_multiplier
        return multiplier

    @staticmethod
    def compute_effort_for_option(
        current_opt_id: str,
        target_opt: OptionDef,
        data_level: int,
    ) -> tuple[int, int, int]:
        """Devolve `(base_effort, data_extra, total_effort)` para adotar ou remover uma opção."""
        if target_opt.id == current_opt_id:
            return 0, 0, 0
        base = target_opt.transition_effort.get(current_opt_id, target_opt.effort_to_adopt)
        data_extra = target_opt.effort_per_data_level * data_level
        return base, data_extra, base + data_extra

    @staticmethod
    def compute_locks_and_commitments(
        scenario: ScenarioDef,
        round_number: int,
        current_choices: dict[str, str],
        current_locks: dict[str, int],
        current_commitments: dict[str, float],
        new_choices: dict[str, str],
    ) -> tuple[dict[str, int], dict[str, float]]:
        """Atualiza contratos ativos e piso mínimo de cobrança após aplicar as escolhas."""
        _, _, calculated_cost, _, _ = SimulationEngine.compute_cost(scenario, new_choices)
        next_locks: dict[str, int] = {}
        next_commitments: dict[str, float] = {}
        for dec in scenario.decisions:
            prev_lock = current_locks.get(dec.id, 0)
            new_opt_id = new_choices[dec.id]
            prev_opt_id = current_choices[dec.id]
            if new_opt_id != prev_opt_id:
                opt = scenario.option_for(dec.id, new_opt_id)
                if opt.contract_rounds > 1:
                    next_locks[dec.id] = round_number + opt.contract_rounds - 1
                    if opt.commit_floor_ratio > 0:
                        next_commitments[dec.id] = round(
                            calculated_cost * opt.commit_floor_ratio, 0
                        )
            elif prev_lock >= round_number:
                next_locks[dec.id] = prev_lock
                if dec.id in current_commitments:
                    next_commitments[dec.id] = current_commitments[dec.id]
        return next_locks, next_commitments

    @staticmethod
    def _collect_stages(selected: dict[str, OptionDef]) -> dict[str, StageSpec]:
        """Reúne o `StageSpec` ativo de cada componente."""
        stages: dict[str, StageSpec] = {}
        for opt in selected.values():
            for st in opt.stages:
                stages[st.component_id] = st
        return stages

    @staticmethod
    def _preview_stage_loads(
        scenario: ScenarioDef,
        round_def: RoundDef,
        selected: dict[str, OptionDef],
    ) -> list[StageLoadPreview]:
        """Calcula carga, capacidade e uso (`u`) por etapa e fluxo sem latência nem disp."""
        stages = SimulationEngine._collect_stages(selected)
        sorted_components = sorted(scenario.components, key=lambda c: c.order)
        sorted_flows = sorted(scenario.flows, key=lambda f: f.order)
        previews: list[StageLoadPreview] = []

        for flow in sorted_flows:
            current_load = round_def.flows_rps[flow.id]
            for comp in sorted_components:
                if flow.id not in comp.flows:
                    continue
                st = stages.get(comp.id)
                if st is None or st.passthrough:
                    previews.append(
                        StageLoadPreview(
                            flow_id=flow.id,
                            flow_label=flow.label,
                            component_id=comp.id,
                            component_label=comp.label,
                            passthrough=True,
                            load_in_rps=round(current_load, 1),
                            capacity_rps=None,
                            utilization=0.0,
                            absorb_fraction=0.0,
                            dropped_rps=0.0,
                            saturated=False,
                        )
                    )
                    continue
                cap = st.capacity.get(flow.id)
                absorb = st.absorb_fraction.get(flow.id, 0.0)
                if cap is None:
                    util = 0.0
                    dropped = 0.0
                    saturated = False
                elif current_load <= 0.0:
                    util = 0.0
                    dropped = 0.0
                    saturated = False
                elif cap <= 0.0:
                    util = 99.0
                    dropped = current_load
                    saturated = True
                else:
                    util = current_load / cap
                    if util >= 1.0:
                        dropped = current_load - cap
                        saturated = True
                    else:
                        dropped = 0.0
                        saturated = False
                previews.append(
                    StageLoadPreview(
                        flow_id=flow.id,
                        flow_label=flow.label,
                        component_id=comp.id,
                        component_label=comp.label,
                        passthrough=False,
                        load_in_rps=round(current_load, 1),
                        capacity_rps=cap,
                        utilization=round(util, 4),
                        absorb_fraction=absorb,
                        dropped_rps=round(dropped, 1),
                        saturated=saturated,
                    )
                )
                surviving = max(0.0, current_load - dropped)
                current_load = surviving * (1.0 - absorb)
        return previews

    @staticmethod
    def quote(
        scenario: ScenarioDef,
        round_def: RoundDef,
        current_choices: dict[str, str],
        current_locks: dict[str, int],
        cash_balance: float,
        proposed_choices: dict[str, str],
        current_commitments: dict[str, float] | None = None,
    ) -> QuoteResult:
        """Calcula custo, piso de contrato, saldo aplicado, esforço e carga/uso ao vivo."""
        active_commitments = current_commitments or {}
        selected = SimulationEngine.option_map(scenario, proposed_choices)
        base_cost, discount_amount, calculated_cost, committed_floor, billed_cost = (
            SimulationEngine.compute_cost(scenario, proposed_choices, active_commitments)
        )
        multiplier = SimulationEngine.compute_multiplier(scenario, proposed_choices)
        breakdown: list[EffortItem] = []
        violations: list[str] = []
        effort_used = 0

        for dec in scenario.decisions:
            cur_id = current_choices[dec.id]
            new_id = proposed_choices[dec.id]
            if cur_id == new_id:
                continue
            cur_opt = scenario.option_for(dec.id, cur_id)
            new_opt = scenario.option_for(dec.id, new_id)
            locked_through = current_locks.get(dec.id, 0)
            if locked_through >= round_def.number:
                violations.append(
                    f"Contrato ativo em '{dec.title}': '{cur_opt.label}' só pode ser trocada "
                    f"após a rodada {locked_through}."
                )
            base_eff, data_extra, total_eff = SimulationEngine.compute_effort_for_option(
                cur_id, new_opt, round_def.data_level
            )
            effort_used += total_eff
            breakdown.append(
                EffortItem(
                    decision_id=dec.id,
                    decision_title=dec.title,
                    from_option_id=cur_id,
                    from_option_label=cur_opt.label,
                    to_option_id=new_id,
                    to_option_label=new_opt.label,
                    base_effort=base_eff,
                    data_extra=data_extra,
                    total_effort=total_eff,
                )
            )

        if effort_used > round_def.effort_limit:
            violations.append(
                f"Esforço total ({effort_used}) passa do limite da rodada "
                f"({round_def.effort_limit})."
            )

        applied_cash, cash_cap_amount = SimulationEngine.compute_applied_cash(
            round_def, cash_balance
        )
        effective_budget = round(round_def.budget_monthly + applied_cash, 0)
        stage_loads = SimulationEngine._preview_stage_loads(scenario, round_def, selected)
        return QuoteResult(
            base_cost=base_cost,
            discount_amount=discount_amount,
            calculated_cost=calculated_cost,
            committed_floor=committed_floor,
            monthly_cost=billed_cost,
            cost_multiplier=multiplier,
            budget_monthly=round_def.budget_monthly,
            cash_balance=round(cash_balance, 0),
            applied_cash=applied_cash,
            cash_cap_amount=cash_cap_amount,
            effective_budget=effective_budget,
            effort_used=effort_used,
            effort_limit=round_def.effort_limit,
            effort_breakdown=breakdown,
            stage_loads=stage_loads,
            violations=violations,
            is_valid=len(violations) == 0,
        )

    @staticmethod
    def _stage_availability(stage: StageSpec) -> float:
        """Disponibilidade da etapa considerando cópias independentes `1 - (1 - a)^n`."""
        if stage.passthrough:
            return 1.0
        return 1.0 - (1.0 - stage.availability) ** stage.replicas

    @staticmethod
    def _flow_region_rtt_map(
        scenario: ScenarioDef,
        round_def: RoundDef,
        flow_id: str,
        selected: dict[str, OptionDef],
        stages: dict[str, StageSpec],
    ) -> dict[str, float]:
        """Calcula a distância efetiva de rede para um fluxo específico.

        Regra única: distância_base - redução_de_regiões - reduções_das_etapas_que_atendem_o_fluxo,
        com piso mínimo de 15 ms.
        """
        flow_component_ids = {c.id for c in scenario.components if flow_id in c.flows}
        rtts: dict[str, float] = {}
        for rl in round_def.regions:
            reduction = 0.0
            for opt in selected.values():
                reduction += opt.region_rtt_reduction_ms.get(rl.region_id, 0.0)
            for comp_id, st in stages.items():
                if comp_id in flow_component_ids and not st.passthrough:
                    reduction += st.region_rtt_reduction_ms.get(rl.region_id, 0.0)
            rtts[rl.region_id] = max(MIN_RTT_MS, rl.rtt_ms - reduction)
        return rtts

    @staticmethod
    def _score_ratio_lower_better(actual: float, target: float, zero_at: float) -> float:
        """Pontuação proporcional [0, 1] para metas em que menor é melhor."""
        if actual <= target:
            return 1.0
        if actual >= zero_at:
            return 0.0
        return (zero_at - actual) / (zero_at - target)

    @staticmethod
    def _score_ratio_higher_better(actual: float, target: float, zero_at: float) -> float:
        """Pontuação proporcional [0, 1] para metas em que maior é melhor."""
        if actual >= target:
            return 1.0
        if actual <= zero_at:
            return 0.0
        return (actual - zero_at) / (target - zero_at)

    @staticmethod
    def _evaluate_requirement(
        scenario: ScenarioDef,
        req: RequirementDef,
        flows: dict[str, FlowResult],
        effective_availability: float,
        saturation_error_rate: float,
        monthly_cost: float,
        applied_cash: float,
        active_tags: set[str],
    ) -> RequirementResult:
        """Avalia um único requisito da rodada com meta, valor obtido, pontos e eliminatório."""
        if req.kind == RequirementKind.BOOLEAN_TAG:
            if req.required_tag is not None:
                met = req.required_tag in active_tags
                target_disp = "Sim"
                actual_disp = "Sim" if met else "Não"
            else:
                assert req.forbidden_tag is not None
                met = req.forbidden_tag not in active_tags
                target_disp = "Não pode ocorrer"
                actual_disp = "Sem conflito" if met else "Violado"
            ratio = 1.0 if met else 0.0
            triggered = req.eliminatory_cap is not None and not met
            return RequirementResult(
                id=req.id,
                kind=req.kind,
                label=req.label,
                description=req.description,
                weight=req.weight,
                earned_points=round(req.weight * ratio, 1),
                ratio=ratio,
                met=met,
                eliminatory_cap=req.eliminatory_cap,
                eliminatory_triggered=triggered,
                target_display=target_disp,
                actual_display=actual_disp,
                actual_value=1.0 if met else 0.0,
                target_value=1.0,
                unit="bool",
            )

        assert req.target is not None and req.zero_at is not None
        if req.kind == RequirementKind.LATENCY_MAX:
            assert req.flow_id is not None
            flow_res = flows[req.flow_id]
            if req.region_id is not None:
                actual = flow_res.region_latency_ms[req.region_id]
            else:
                actual = flow_res.weighted_latency_ms
            ratio = SimulationEngine._score_ratio_lower_better(actual, req.target, req.zero_at)
            met = actual <= req.target + 1e-9
            triggered = req.eliminatory_cap is not None and (
                (req.eliminatory_above is not None and actual > req.eliminatory_above + 1e-9)
                or (req.eliminatory_above is None and not met)
            )
            return RequirementResult(
                id=req.id,
                kind=req.kind,
                label=req.label,
                description=req.description,
                weight=req.weight,
                earned_points=round(req.weight * ratio, 1),
                ratio=ratio,
                met=met,
                eliminatory_cap=req.eliminatory_cap,
                eliminatory_triggered=triggered,
                target_display=f"até {NumberFormatter.latency(req.target)}",
                actual_display=NumberFormatter.latency(actual),
                actual_value=round(actual, 1),
                target_value=req.target,
                unit="ms",
            )

        if req.kind == RequirementKind.AVAILABILITY_MIN:
            ratio = SimulationEngine._score_ratio_higher_better(
                effective_availability, req.target, req.zero_at
            )
            met = effective_availability + 1e-9 >= req.target
            triggered = req.eliminatory_cap is not None and not met
            return RequirementResult(
                id=req.id,
                kind=req.kind,
                label=req.label,
                description=req.description,
                weight=req.weight,
                earned_points=round(req.weight * ratio, 1),
                ratio=ratio,
                met=met,
                eliminatory_cap=req.eliminatory_cap,
                eliminatory_triggered=triggered,
                target_display=f"mín. {NumberFormatter.percent(req.target, 2)}",
                actual_display=NumberFormatter.availability(effective_availability),
                actual_value=round(effective_availability, 6),
                target_value=req.target,
                unit="pct",
            )

        if req.kind == RequirementKind.ERROR_RATE_MAX:
            ratio = SimulationEngine._score_ratio_lower_better(
                saturation_error_rate, req.target, req.zero_at
            )
            met = saturation_error_rate <= req.target + 1e-9
            triggered = req.eliminatory_cap is not None and (
                (
                    req.eliminatory_above is not None
                    and saturation_error_rate > req.eliminatory_above + 1e-9
                )
                or (req.eliminatory_above is None and not met)
            )
            return RequirementResult(
                id=req.id,
                kind=req.kind,
                label=req.label,
                description=req.description,
                weight=req.weight,
                earned_points=round(req.weight * ratio, 1),
                ratio=ratio,
                met=met,
                eliminatory_cap=req.eliminatory_cap,
                eliminatory_triggered=triggered,
                target_display=f"até {NumberFormatter.percent(req.target, 1)}",
                actual_display=NumberFormatter.percent(saturation_error_rate, 1),
                actual_value=round(saturation_error_rate, 5),
                target_value=req.target,
                unit="pct",
            )

        # COST_MAX: usa somente o saldo efetivamente aplicado (teto de 20% se positivo).
        target_cost = req.target + (applied_cash if req.use_cash_balance else 0.0)
        zero_cost = req.zero_at + (applied_cash if req.use_cash_balance else 0.0)
        ratio = SimulationEngine._score_ratio_lower_better(monthly_cost, target_cost, zero_cost)
        met = monthly_cost <= target_cost + 1e-6
        triggered = req.eliminatory_cap is not None and not met
        return RequirementResult(
            id=req.id,
            kind=req.kind,
            label=req.label,
            description=req.description,
            weight=req.weight,
            earned_points=round(req.weight * ratio, 1),
            ratio=ratio,
            met=met,
            eliminatory_cap=req.eliminatory_cap,
            eliminatory_triggered=triggered,
            target_display=f"até {NumberFormatter.currency(target_cost, scenario.currency)}",
            actual_display=NumberFormatter.currency(monthly_cost, scenario.currency),
            actual_value=round(monthly_cost, 0),
            target_value=round(target_cost, 0),
            unit="currency",
        )

    @staticmethod
    def simulate(
        scenario: ScenarioDef,
        round_def: RoundDef,
        choices: dict[str, str],
        current_choices: dict[str, str],
        current_locks: dict[str, int],
        cash_balance_before: float,
        current_commitments: dict[str, float] | None = None,
    ) -> RoundSimulation:
        """Executa a simulação completa da rodada para as escolhas informadas."""
        active_commitments = current_commitments or {}
        selected = SimulationEngine.option_map(scenario, choices)
        stages = SimulationEngine._collect_stages(selected)
        _, _, calculated_cost, committed_floor, monthly_cost = SimulationEngine.compute_cost(
            scenario, choices, active_commitments
        )
        applied_cash, cash_cap_amount = SimulationEngine.compute_applied_cash(
            round_def, cash_balance_before
        )

        active_tags: set[str] = set()
        for opt in selected.values():
            active_tags.update(opt.tags)

        # Disponibilidade estrutural: produto de cada etapa ativa (uma vez por etapa).
        infra_availability = 1.0
        for comp in scenario.components:
            st = stages.get(comp.id)
            if st is not None and not st.passthrough:
                infra_availability *= SimulationEngine._stage_availability(st)

        sorted_components = sorted(scenario.components, key=lambda c: c.order)
        sorted_flows = sorted(scenario.flows, key=lambda f: f.order)

        flows_result: dict[str, FlowResult] = {}
        total_initial_rps = 0.0
        total_dropped_rps = 0.0
        bottleneck: BottleneckInfo | None = None

        for flow in sorted_flows:
            flow_rtt_ms = SimulationEngine._flow_region_rtt_map(
                scenario, round_def, flow.id, selected, stages
            )
            initial_rps = round_def.flows_rps[flow.id]
            current_load = initial_rps
            dropped_in_flow = 0.0
            total_stage_ms = 0.0
            stage_metrics: list[StageMetric] = []

            for comp in sorted_components:
                if flow.id not in comp.flows:
                    continue
                st = stages.get(comp.id)
                if st is None or st.passthrough:
                    stage_metrics.append(
                        StageMetric(
                            component_id=comp.id,
                            component_label=comp.label,
                            flow_id=flow.id,
                            passthrough=True,
                            load_in_rps=round(current_load, 1),
                            capacity_rps=None,
                            utilization=0.0,
                            base_latency_ms=0.0,
                            stage_latency_ms=0.0,
                            absorb_fraction=0.0,
                            dropped_rps=0.0,
                            saturated=False,
                            stage_availability=1.0,
                            replicas=1,
                        )
                    )
                    continue

                cap = st.capacity.get(flow.id)
                base_ms = st.base_latency_ms.get(flow.id, 0.0)
                absorb = st.absorb_fraction.get(flow.id, 0.0)
                st_avail = SimulationEngine._stage_availability(st)

                if cap is None:
                    util = 0.0
                    dropped = 0.0
                    saturated = False
                    stage_ms = min(st.latency_cap_ms, base_ms)
                elif current_load <= 0.0:
                    util = 0.0
                    dropped = 0.0
                    saturated = False
                    stage_ms = 0.0
                elif cap <= 0.0:
                    util = 99.0
                    dropped = current_load
                    saturated = True
                    stage_ms = st.latency_cap_ms
                else:
                    util = current_load / cap
                    if util >= 1.0:
                        dropped = current_load - cap
                        saturated = True
                        stage_ms = st.latency_cap_ms
                    else:
                        dropped = 0.0
                        saturated = False
                        stage_ms = min(st.latency_cap_ms, base_ms / (1.0 - util))

                dropped_in_flow += dropped
                total_stage_ms += stage_ms
                stage_metrics.append(
                    StageMetric(
                        component_id=comp.id,
                        component_label=comp.label,
                        flow_id=flow.id,
                        passthrough=False,
                        load_in_rps=round(current_load, 1),
                        capacity_rps=cap,
                        utilization=round(util, 4),
                        base_latency_ms=base_ms,
                        stage_latency_ms=round(stage_ms, 1),
                        absorb_fraction=absorb,
                        dropped_rps=round(dropped, 1),
                        saturated=saturated,
                        stage_availability=round(st_avail, 6),
                        replicas=st.replicas,
                    )
                )

                candidate = BottleneckInfo(
                    component_id=comp.id,
                    component_label=comp.label,
                    flow_id=flow.id,
                    flow_label=flow.label,
                    utilization=round(util, 4),
                    stage_latency_ms=round(stage_ms, 1),
                    dropped_rps=round(dropped, 1),
                    saturated=saturated,
                )
                if cap is not None and (
                    bottleneck is None
                    or (candidate.utilization, candidate.stage_latency_ms, candidate.dropped_rps)
                    > (bottleneck.utilization, bottleneck.stage_latency_ms, bottleneck.dropped_rps)
                ):
                    bottleneck = candidate

                surviving = max(0.0, current_load - dropped)
                current_load = surviving * (1.0 - absorb)

            region_latencies = {
                rl.region_id: round(total_stage_ms + flow_rtt_ms[rl.region_id], 1)
                for rl in round_def.regions
            }
            weighted_latency = sum(
                rl.traffic_share * (total_stage_ms + flow_rtt_ms[rl.region_id])
                for rl in round_def.regions
            )
            error_rate = dropped_in_flow / initial_rps if initial_rps > 0 else 0.0
            flows_result[flow.id] = FlowResult(
                flow_id=flow.id,
                flow_label=flow.label,
                initial_rps=initial_rps,
                dropped_rps=round(dropped_in_flow, 1),
                error_rate=error_rate,
                stage_latency_ms=round(total_stage_ms, 1),
                region_rtt_ms={k: round(v, 1) for k, v in flow_rtt_ms.items()},
                region_latency_ms=region_latencies,
                weighted_latency_ms=round(weighted_latency, 1),
                stages=stage_metrics,
            )
            total_initial_rps += initial_rps
            total_dropped_rps += dropped_in_flow

        saturation_error_rate = (
            total_dropped_rps / total_initial_rps if total_initial_rps > 0 else 0.0
        )
        effective_availability = infra_availability * (1.0 - saturation_error_rate)

        req_results = [
            SimulationEngine._evaluate_requirement(
                scenario=scenario,
                req=req,
                flows=flows_result,
                effective_availability=effective_availability,
                saturation_error_rate=saturation_error_rate,
                monthly_cost=monthly_cost,
                applied_cash=applied_cash,
                active_tags=active_tags,
            )
            for req in round_def.requirements
        ]
        raw_score = round(min(100.0, max(0.0, sum(r.earned_points for r in req_results))), 1)
        score = raw_score
        capped_by: str | None = None
        for r in req_results:
            if (
                r.eliminatory_triggered
                and r.eliminatory_cap is not None
                and r.eliminatory_cap < score
            ):
                score = round(r.eliminatory_cap, 1)
                capped_by = r.label

        effort_used = 0
        for dec in scenario.decisions:
            cur_id = current_choices[dec.id]
            new_id = choices[dec.id]
            if cur_id != new_id:
                new_opt = scenario.option_for(dec.id, new_id)
                _, _, total_eff = SimulationEngine.compute_effort_for_option(
                    cur_id, new_opt, round_def.data_level
                )
                effort_used += total_eff

        cash_delta = round(round_def.budget_monthly - monthly_cost, 0)
        cash_balance_after = round(cash_balance_before + cash_delta, 0)
        effective_budget = round(round_def.budget_monthly + applied_cash, 0)
        new_locks, new_commitments = SimulationEngine.compute_locks_and_commitments(
            scenario,
            round_def.number,
            current_choices,
            current_locks,
            active_commitments,
            choices,
        )
        primary_flow_rtt = flows_result[sorted_flows[0].id].region_rtt_ms

        return RoundSimulation(
            round_number=round_def.number,
            round_id=round_def.id,
            round_title=round_def.title,
            raw_score=raw_score,
            score=score,
            capped_by=capped_by,
            grade=GradeScale.from_score(score),
            calculated_cost=calculated_cost,
            committed_floor=committed_floor,
            monthly_cost=monthly_cost,
            budget_monthly=round_def.budget_monthly,
            cash_balance_before=round(cash_balance_before, 0),
            applied_cash=applied_cash,
            cash_cap_amount=cash_cap_amount,
            cash_delta=cash_delta,
            cash_balance_after=cash_balance_after,
            effective_budget=effective_budget,
            effort_used=effort_used,
            effort_limit=round_def.effort_limit,
            infra_availability=round(infra_availability, 6),
            saturation_error_rate=round(saturation_error_rate, 6),
            effective_availability=round(effective_availability, 6),
            flows=flows_result,
            region_rtt_ms=primary_flow_rtt,
            requirements=req_results,
            bottleneck=bottleneck,
            active_tags=sorted(active_tags),
            new_locks=new_locks,
            new_commitments=new_commitments,
        )


class TradeoffAnalyzer:
    """Compara a proposta submetida com vizinhas válidas (uma decisão diferente)."""

    @staticmethod
    def _find_comment(
        gabarito: GabaritoDef, round_id: str, decision_id: str, option_id: str
    ) -> str | None:
        """Busca comentário editorial específico no gabarito, se houver."""
        for item in gabarito.tradeoff_comments:
            if item.round_id == round_id and item.decision_id == decision_id:
                if item.option_id == option_id:
                    return item.comment
        for item in gabarito.tradeoff_comments:
            if (
                item.round_id == round_id
                and item.decision_id == decision_id
                and item.option_id is None
            ):
                return item.comment
        return None

    @staticmethod
    def analyze(
        scenario: ScenarioDef,
        gabarito: GabaritoDef,
        round_def: RoundDef,
        submitted_choices: dict[str, str],
        previous_choices: dict[str, str],
        previous_locks: dict[str, int],
        cash_balance_before: float,
        submitted_sim: RoundSimulation,
        previous_commitments: dict[str, float] | None = None,
    ) -> TradeoffResult:
        """Encontra a vizinha válida mais instrutiva respeitando contratos e esforço."""
        primary_flow = sorted(scenario.flows, key=lambda f: f.order)[0]
        better: list[tuple[float, float, str, str, str, RoundSimulation]] = []
        cheaper: list[tuple[float, float, str, str, str, RoundSimulation]] = []
        others: list[tuple[float, str, str, str, RoundSimulation]] = []

        for dec in scenario.decisions:
            cur_submitted = submitted_choices[dec.id]
            for opt in dec.options:
                if opt.id == cur_submitted:
                    continue
                candidate = dict(submitted_choices)
                candidate[dec.id] = opt.id
                quote = SimulationEngine.quote(
                    scenario=scenario,
                    round_def=round_def,
                    current_choices=previous_choices,
                    current_locks=previous_locks,
                    cash_balance=cash_balance_before,
                    proposed_choices=candidate,
                    current_commitments=previous_commitments,
                )
                if not quote.is_valid:
                    continue
                sim = SimulationEngine.simulate(
                    scenario=scenario,
                    round_def=round_def,
                    choices=candidate,
                    current_choices=previous_choices,
                    current_locks=previous_locks,
                    cash_balance_before=cash_balance_before,
                    current_commitments=previous_commitments,
                )
                score_delta = round(sim.score - submitted_sim.score, 1)
                cost_delta = round(sim.monthly_cost - submitted_sim.monthly_cost, 0)
                if score_delta > 0.0:
                    better.append((score_delta, -cost_delta, dec.id, dec.title, opt.id, sim))
                elif cost_delta < 0.0 and score_delta >= -12.0:
                    cheaper.append((-cost_delta, score_delta, dec.id, dec.title, opt.id, sim))
                else:
                    others.append((abs(score_delta), dec.id, dec.title, opt.id, sim))

        if better:
            better.sort(key=lambda item: (item[0], item[1]), reverse=True)
            _, _, dec_id, dec_title, opt_id, alt = better[0]
            has_better = True
        elif cheaper:
            cheaper.sort(key=lambda item: (item[0], item[1]), reverse=True)
            _, _, dec_id, dec_title, opt_id, alt = cheaper[0]
            has_better = False
        elif others:
            others.sort(key=lambda item: item[0])
            _, dec_id, dec_title, opt_id, alt = others[0]
            has_better = False
        else:
            return TradeoffResult(
                available=False,
                has_better_neighbor=False,
                headline="Nenhuma vizinha válida nesta rodada.",
                summary=(
                    "Os contratos ativos e o limite de esforço bloquearam qualquer troca "
                    "isolada diferente do que você colocou no ar."
                ),
            )

        from_opt = scenario.option_for(dec_id, submitted_choices[dec_id])
        to_opt = scenario.option_for(dec_id, opt_id)
        score_delta = round(alt.score - submitted_sim.score, 1)
        cost_delta = round(alt.monthly_cost - submitted_sim.monthly_cost, 0)
        lat_from = submitted_sim.flows[primary_flow.id].weighted_latency_ms
        lat_to = alt.flows[primary_flow.id].weighted_latency_ms
        lat_delta = round(lat_to - lat_from, 1)

        if cost_delta > 0:
            cost_phrase = (
                f"você pagaria {NumberFormatter.currency(cost_delta, scenario.currency)} a mais"
            )
        elif cost_delta < 0:
            cost_phrase = (
                f"você economizaria {NumberFormatter.currency(-cost_delta, scenario.currency)}"
            )
        else:
            cost_phrase = "o custo mensal ficaria igual"

        if lat_delta < 0:
            lat_phrase = (
                f"o tempo de {primary_flow.label.lower()} cairia de "
                f"{NumberFormatter.latency(lat_from)} para {NumberFormatter.latency(lat_to)}"
            )
        elif lat_delta > 0:
            lat_phrase = (
                f"o tempo de {primary_flow.label.lower()} subiria de "
                f"{NumberFormatter.latency(lat_from)} para {NumberFormatter.latency(lat_to)}"
            )
        else:
            lat_phrase = (
                f"o tempo de {primary_flow.label.lower()} seguiria em "
                f"{NumberFormatter.latency(lat_from)}"
            )

        score_delta_str = f"{score_delta:.1f}".replace(".", ",")
        score_from_str = f"{submitted_sim.score:.1f}".replace(".", ",")
        score_to_str = f"{alt.score:.1f}".replace(".", ",")
        if has_better:
            headline = f"Com '{to_opt.label}' em {dec_title}, a nota subiria +{score_delta_str}."
        else:
            headline = f"Comparação próxima: '{to_opt.label}' em {dec_title}."

        summary = (
            f"Com '{to_opt.label}' no lugar de '{from_opt.label}', {cost_phrase} "
            f"e {lat_phrase}. Nota iria de {score_from_str} para {score_to_str}."
        )
        comment = TradeoffAnalyzer._find_comment(gabarito, round_def.id, dec_id, opt_id)

        return TradeoffResult(
            available=True,
            has_better_neighbor=has_better,
            headline=headline,
            summary=summary,
            decision_id=dec_id,
            decision_title=dec_title,
            from_option_id=from_opt.id,
            from_option_label=from_opt.label,
            to_option_id=to_opt.id,
            to_option_label=to_opt.label,
            score_from=submitted_sim.score,
            score_to=alt.score,
            score_delta=score_delta,
            cost_from=submitted_sim.monthly_cost,
            cost_to=alt.monthly_cost,
            cost_delta=cost_delta,
            latency_flow_label=primary_flow.label,
            latency_from_ms=lat_from,
            latency_to_ms=lat_to,
            latency_delta_ms=lat_delta,
            availability_from=submitted_sim.effective_availability,
            availability_to=alt.effective_availability,
            effort_used=alt.effort_used,
            editorial_comment=comment,
        )

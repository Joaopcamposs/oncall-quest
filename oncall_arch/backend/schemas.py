"""Payloads tipados da API HTTP do módulo OnCall Arch."""

from pydantic import BaseModel, ConfigDict, Field

from oncall_arch.backend.domain.scenario import (
    DiagramRole,
    Difficulty,
    GlossaryEntry,
    Grade,
    RequirementKind,
)


class FieldError(BaseModel):
    """Campo recusado na validação, sem devolver o valor enviado."""

    field: str
    message: str


class ErrorResponse(BaseModel):
    """Formato único de erro da API."""

    error: str
    details: list[FieldError] | None = None


class ScenarioSummaryResponse(BaseModel):
    """Cartão de cenário exibido na tela inicial."""

    id: str
    title: str
    subtitle: str
    difficulty: Difficulty
    difficulty_label: str
    duration: str
    summary: str
    round_count: int
    decision_count: int


class CreateSessionRequest(BaseModel):
    """Corpo de `POST /api/sessions`."""

    model_config = ConfigDict(extra="forbid")

    scenario_id: str = Field(min_length=1, max_length=64)


class CreateSessionResponse(BaseModel):
    """Resposta `201` com o identificador da nova partida."""

    session_id: str


class ChoicesRequest(BaseModel):
    """Mapa `decision_id -> option_id` enviado em `/quote` e `/rounds/{n}`."""

    model_config = ConfigDict(extra="forbid")

    choices: dict[str, str]


class FlowPayload(BaseModel):
    """Definição pública de um fluxo de tráfego."""

    id: str
    label: str
    description: str
    order: int


class RegionPayload(BaseModel):
    """Definição pública de uma região geográfica."""

    id: str
    label: str


class ComponentPayload(BaseModel):
    """Definição pública de uma etapa do pipeline."""

    id: str
    label: str
    description: str
    flows: list[str]
    order: int
    diagram_role: DiagramRole


class StagePayload(BaseModel):
    """Números públicos de uma opção sobre uma etapa do pipeline."""

    component_id: str
    passthrough: bool
    capacity: dict[str, float]
    base_latency_ms: dict[str, float]
    latency_cap_ms: float
    availability: float
    replicas: int
    absorb_fraction: dict[str, float]
    region_rtt_reduction_ms: dict[str, float]
    note: str


class OptionPayload(BaseModel):
    """Opção de decisão enriquecida com custo de adoção a partir do estado atual."""

    id: str
    label: str
    summary: str
    badge: str
    monthly_cost: float
    cost_multiplier: float
    discountable: bool
    contract_rounds: int
    commit_floor_ratio: float
    auto_revert_to_initial: bool
    remove_reason: str
    effort_to_adopt: int
    effort_per_data_level: int
    base_effort_from_current: int
    data_extra_from_current: int
    total_effort_from_current: int
    is_current: bool
    exceeds_game_end: bool = False
    disabled_reason: str = ""
    tags: list[str]
    tag_labels: dict[str, str]
    region_rtt_reduction_ms: dict[str, float]
    stages: list[StagePayload]


class DecisionPayload(BaseModel):
    """Decisão de arquitetura com estado atual, trava de contrato e opções disponíveis."""

    id: str
    title: str
    description: str
    structural: bool
    current_option_id: str
    is_locked: bool
    locked_through_round: int | None
    options: list[OptionPayload]


class RoundRegionPayload(BaseModel):
    """Tráfego e RTT base de uma região na rodada atual ou passada."""

    region_id: str
    region_label: str
    traffic_share: float
    rtt_ms: float


class RequirementBriefPayload(BaseModel):
    """Meta pública da rodada atual (sem revelar rodadas futuras)."""

    id: str
    kind: RequirementKind
    label: str
    description: str
    weight: float
    flow_id: str | None
    region_id: str | None
    target_display: str
    zero_at_display: str
    use_cash_balance: bool
    required_tag: str | None = None
    forbidden_tag: str | None = None
    eliminatory_cap: float | None = None
    eliminatory_note: str = ""


class RoundBriefPayload(BaseModel):
    """Informações completas da rodada atual."""

    number: int
    id: str
    title: str
    briefing: str
    change_summary: str
    effort_limit: int
    data_level: int
    data_label: str
    budget_monthly: float
    use_cash_balance: bool
    cash_carryover_cap_ratio: float
    applied_cash: float
    cash_cap_amount: float
    effective_budget: float
    flows_rps: dict[str, float]
    regions: list[RoundRegionPayload]
    requirements: list[RequirementBriefPayload]


class EffortItemPayload(BaseModel):
    """Detalhe de esforço de uma troca individual."""

    decision_id: str
    decision_title: str
    from_option_id: str
    from_option_label: str
    to_option_id: str
    to_option_label: str
    base_effort: int
    data_extra: int
    total_effort: int


class StageLoadPreviewPayload(BaseModel):
    """Prévia ao vivo de carga, capacidade e uso (`u`) sem latência nem disponibilidade."""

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


class QuoteResponse(BaseModel):
    """Resposta de `/quote`: custo, piso ativo/proposto, saldo aplicado, esforço e carga/uso."""

    base_cost: float
    discount_amount: float
    calculated_cost: float
    committed_floor: float
    proposed_contract_floor: float
    proposed_contract_end_round: int | None
    proposed_contract_label: str | None
    discountable_cap: float | None
    monthly_cost: float
    cost_multiplier: float
    budget_monthly: float
    cash_balance: float
    applied_cash: float
    cash_cap_amount: float
    effective_budget: float
    effort_used: int
    effort_limit: int
    effort_breakdown: list[EffortItemPayload]
    stage_loads: list[StageLoadPreviewPayload]
    violations: list[str]
    is_valid: bool
    active_tags: list[str] = Field(default_factory=list)
    cost_target_effective: float | None = None
    cost_zero_at_effective: float | None = None
    exceeds_cost_target: bool = False
    exceeds_cost_zero_at: bool = False
    missing_to_estimate: list[str]


class RehearsalResponse(BaseModel):
    """Resultado do único ensaio por rodada: tempo, disp. e falhas, sem nota nem veredito."""

    round_number: int
    choices: dict[str, str]
    calculated_cost: float
    committed_floor: float
    monthly_cost: float
    infra_availability: float
    saturation_error_rate: float
    effective_availability: float
    active_tags: list[str] = Field(default_factory=list)
    flows: dict[str, FlowResultPayload]


class StageMetricPayload(BaseModel):
    """Métrica calculada de uma etapa em um fluxo após submeter a rodada."""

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


class FlowResultPayload(BaseModel):
    """Resultado consolidado de um fluxo após submeter a rodada."""

    flow_id: str
    flow_label: str
    initial_rps: float
    dropped_rps: float
    error_rate: float
    stage_latency_ms: float
    region_rtt_ms: dict[str, float]
    region_latency_ms: dict[str, float]
    weighted_latency_ms: float
    stages: list[StageMetricPayload]


class RequirementResultPayload(BaseModel):
    """Avaliação detalhada de um requisito após submeter a rodada."""

    id: str
    kind: RequirementKind
    label: str
    description: str
    weight: float
    earned_points: float
    ratio: float
    met: bool
    eliminatory_cap: float | None = None
    eliminatory_triggered: bool = False
    target_display: str
    actual_display: str
    actual_value: float | None
    target_value: float | None
    unit: str


class BottleneckPayload(BaseModel):
    """Etapa que mais pressionou o sistema na rodada."""

    component_id: str
    component_label: str
    flow_id: str
    flow_label: str
    utilization: float
    stage_latency_ms: float
    dropped_rps: float
    saturated: bool


class RoundSimulationPayload(BaseModel):
    """Resultado calculado da rodada submetida."""

    round_number: int
    round_id: str
    round_title: str
    raw_score: float
    score: float
    capped_by: str | None = None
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
    flows: dict[str, FlowResultPayload]
    region_rtt_ms: dict[str, float]
    requirements: list[RequirementResultPayload]
    bottleneck: BottleneckPayload | None
    active_tags: list[str]
    new_locks: dict[str, int]
    new_commitments: dict[str, float]


class TradeoffPayload(BaseModel):
    """Comparação neutra com uma vizinha válida (tempo, disp., custo e contrato — sem nota)."""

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
    cost_from: float | None = None
    cost_to: float | None = None
    cost_delta: float | None = None
    latency_flow_label: str | None = None
    latency_from_ms: float | None = None
    latency_to_ms: float | None = None
    latency_delta_ms: float | None = None
    availability_from: float | None = None
    availability_to: float | None = None
    contract_rounds: int | None = None
    contract_floor: float | None = None
    effort_used: int | None = None
    editorial_comment: str | None = None


class HistoryEntryPayload(BaseModel):
    """Uma rodada já concluída no histórico da partida."""

    round_number: int
    round_id: str
    choices: dict[str, str]
    result: RoundSimulationPayload
    tradeoff: TradeoffPayload


class ExamplePathSummaryPayload(BaseModel):
    """Caminho alternativo do gabarito revelado no fim (sem lista de escolhas por rodada)."""

    id: str
    title: str
    summary: str
    final_score: float
    grade: Grade


class FinalSummaryPayload(BaseModel):
    """Fechamento completo da partida após a última rodada."""

    final_score: float
    grade: Grade
    total_rounds: int
    final_cash_balance: float
    trap_note: str
    example_paths: list[ExamplePathSummaryPayload]


class SessionStateResponse(BaseModel):
    """Estado público da partida (sem vazar rodadas futuras nem gabarito antecipado)."""

    session_id: str
    scenario_id: str
    scenario_title: str
    scenario_subtitle: str
    difficulty: Difficulty
    difficulty_label: str
    situation: str
    currency: str
    total_rounds: int
    current_round_number: int
    finished: bool
    cash_balance: float
    current_monthly_cost: float
    current_choices: dict[str, str]
    current_locks: dict[str, int]
    current_commitments: dict[str, float]
    committed_floor: float
    discountable_cap: float | None = None
    expired_notices: list[str]
    current_rehearsal: RehearsalResponse | None = None
    tags_legend: dict[str, str]
    glossary: list[GlossaryEntry]
    flows: list[FlowPayload]
    regions: list[RegionPayload]
    components: list[ComponentPayload]
    decisions: list[DecisionPayload]
    current_round: RoundBriefPayload | None
    history: list[HistoryEntryPayload]
    final_summary: FinalSummaryPayload | None


class SubmitRoundResponse(BaseModel):
    """Resposta de `POST /api/sessions/{sid}/rounds/{n}`."""

    result: RoundSimulationPayload
    tradeoff: TradeoffPayload
    session: SessionStateResponse

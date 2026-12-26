"""Modelos tipados de cenário, gabarito e validação estrutural do OnCall Arch."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Difficulty(StrEnum):
    """Dificuldade do cenário exibida na seleção inicial."""

    MEDIUM = "medium"
    HARD = "hard"


class RequirementKind(StrEnum):
    """Tipos de requisito avaliados em cada rodada."""

    LATENCY_MAX = "latency_max"
    AVAILABILITY_MIN = "availability_min"
    COST_MAX = "cost_max"
    ERROR_RATE_MAX = "error_rate_max"
    BOOLEAN_TAG = "boolean_tag"


class Grade(StrEnum):
    """Faixas de nota final e por rodada."""

    S = "S"
    A = "A"
    B = "B"
    C = "C"


class DiagramRole(StrEnum):
    """Papel visual opcional do componente no diagrama SVG (não afeta o cálculo)."""

    EDGE = "edge"
    APP = "app"
    CACHE = "cache"
    QUEUE = "queue"
    DB = "db"
    FAILOVER = "failover"
    GENERIC = "generic"


class StrictModel(BaseModel):
    """Modelo base imutável que recusa campos desconhecidos no YAML."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class GlossaryEntry(StrictModel):
    """Definição curta e concreta de um termo exibido na interface."""

    term: str = Field(min_length=1)
    definition: str = Field(min_length=1)
    example: str = Field(min_length=1)


class FlowDef(StrictModel):
    """Fluxo de tráfego que percorre componentes em ordem (ex.: leitura, escrita)."""

    id: str = Field(min_length=1)
    label: str = Field(min_length=1)
    description: str = Field(min_length=1)
    order: int = Field(ge=0)


class RegionDef(StrictModel):
    """Região geográfica atendida pelo sistema."""

    id: str = Field(min_length=1)
    label: str = Field(min_length=1)


class ComponentDef(StrictModel):
    """Etapa do caminho percorrido pelos fluxos."""

    id: str = Field(min_length=1)
    label: str = Field(min_length=1)
    description: str = Field(min_length=1)
    flows: list[str] = Field(min_length=1)
    order: int = Field(ge=0)
    diagram_role: DiagramRole = DiagramRole.GENERIC


class StageSpec(StrictModel):
    """Efeito de uma opção sobre uma etapa do pipeline."""

    component_id: str = Field(min_length=1)
    passthrough: bool = False
    capacity: dict[str, float] = Field(default_factory=dict)
    base_latency_ms: dict[str, float] = Field(default_factory=dict)
    latency_cap_ms: float = Field(default=5000.0, gt=0)
    availability: float = Field(default=1.0, gt=0, le=1.0)
    replicas: int = Field(default=1, ge=1)
    absorb_fraction: dict[str, float] = Field(default_factory=dict)
    region_rtt_reduction_ms: dict[str, float] = Field(default_factory=dict)
    min_rtt_ms: float = Field(default=10.0, ge=0)
    note: str = ""

    @model_validator(mode="after")
    def validate_ranges(self) -> StageSpec:
        """Garante frações e capacidades válidas em cada fluxo."""
        for flow_id, cap in self.capacity.items():
            if cap < 0:
                raise ValueError(f"Capacidade negativa no fluxo '{flow_id}'.")
        for flow_id, lat in self.base_latency_ms.items():
            if lat < 0:
                raise ValueError(f"Tempo base negativo no fluxo '{flow_id}'.")
        for flow_id, frac in self.absorb_fraction.items():
            if not (0.0 <= frac < 1.0):
                raise ValueError(f"Fração de absorção fora de [0, 1) no fluxo '{flow_id}'.")
        for region_id, red in self.region_rtt_reduction_ms.items():
            if red < 0:
                raise ValueError(f"Redução de RTT negativa na região '{region_id}'.")
        return self


class OptionDef(StrictModel):
    """Opção selecionável dentro de uma decisão de arquitetura."""

    id: str = Field(min_length=1)
    label: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    monthly_cost: float = Field(ge=0)
    effort_to_adopt: int = Field(ge=0)
    effort_per_data_level: int = Field(default=0, ge=0)
    transition_effort: dict[str, int] = Field(default_factory=dict)
    cost_multiplier: float = Field(default=1.0, gt=0)
    discountable: bool = True
    contract_rounds: int = Field(default=0, ge=0)
    commit_floor_ratio: float = Field(default=0.0, ge=0.0, le=1.0)
    auto_revert_to_initial: bool = False
    tags: list[str] = Field(default_factory=list)
    tag_labels: dict[str, str] = Field(default_factory=dict)
    region_rtt_reduction_ms: dict[str, float] = Field(default_factory=dict)
    min_rtt_ms: float = Field(default=10.0, ge=0)
    stages: list[StageSpec] = Field(default_factory=list)
    badge: str = ""
    remove_reason: str = ""


class DecisionDef(StrictModel):
    """Eixo de escolha da arquitetura (ex.: servidores, banco, cache)."""

    id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    description: str = Field(min_length=1)
    structural: bool = True
    initial_option_id: str = Field(min_length=1)
    initial_lock_through_round: int = Field(default=0, ge=0)
    options: list[OptionDef] = Field(min_length=3, max_length=5)

    @model_validator(mode="after")
    def validate_options(self) -> DecisionDef:
        """Confere ids únicos de opções e existência da opção inicial."""
        ids = [opt.id for opt in self.options]
        if len(ids) != len(set(ids)):
            raise ValueError(f"Decisão '{self.id}' tem opções com id duplicado.")
        if self.initial_option_id not in ids:
            raise ValueError(
                f"Decisão '{self.id}': initial_option_id '{self.initial_option_id}' inexistente."
            )
        for opt in self.options:
            for prev_id, effort in opt.transition_effort.items():
                if prev_id not in ids:
                    raise ValueError(
                        f"Decisão '{self.id}', opção '{opt.id}': transition_effort aponta "
                        f"para opção desconhecida '{prev_id}'."
                    )
                if effort < 0:
                    raise ValueError(
                        f"Decisão '{self.id}', opção '{opt.id}': esforço negativo de '{prev_id}'."
                    )
        return self


class RoundRegionLoad(StrictModel):
    """Participação de tráfego e distância base de uma região numa rodada."""

    region_id: str = Field(min_length=1)
    traffic_share: float = Field(gt=0, le=1.0)
    rtt_ms: float = Field(ge=0)


class RequirementDef(StrictModel):
    """Meta avaliada numa rodada, com peso e curva de pontuação parcial."""

    id: str = Field(min_length=1)
    kind: RequirementKind
    label: str = Field(min_length=1)
    description: str = ""
    weight: float = Field(gt=0, le=100)
    flow_id: str | None = None
    region_id: str | None = None
    target: float | None = None
    zero_at: float | None = None
    use_cash_balance: bool = False
    required_tag: str | None = None
    forbidden_tag: str | None = None
    eliminatory_cap: float | None = Field(default=None, ge=0, le=100)
    eliminatory_above: float | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def validate_fields(self) -> RequirementDef:
        """Garante campos coerentes com o tipo do requisito."""
        if self.kind == RequirementKind.BOOLEAN_TAG:
            if bool(self.required_tag) == bool(self.forbidden_tag):
                raise ValueError(
                    f"Requisito '{self.id}': informe exatamente required_tag ou forbidden_tag."
                )
            return self
        if self.target is None or self.zero_at is None:
            raise ValueError(f"Requisito '{self.id}': target e zero_at são obrigatórios.")
        if self.kind in (
            RequirementKind.LATENCY_MAX,
            RequirementKind.COST_MAX,
            RequirementKind.ERROR_RATE_MAX,
        ):
            if self.zero_at <= self.target:
                raise ValueError(f"Requisito '{self.id}': zero_at deve ser maior que target.")
        if self.kind == RequirementKind.AVAILABILITY_MIN and self.zero_at >= self.target:
            raise ValueError(f"Requisito '{self.id}': zero_at deve ser menor que target.")
        if self.kind == RequirementKind.LATENCY_MAX and not self.flow_id:
            raise ValueError(f"Requisito '{self.id}': flow_id é obrigatório para latência.")
        return self


class RoundDef(StrictModel):
    """Uma rodada do cenário com tráfego, limites e requisitos próprios."""

    number: int = Field(ge=1)
    id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    briefing: str = Field(min_length=1)
    change_summary: str = Field(min_length=1)
    effort_limit: int = Field(gt=0)
    data_level: int = Field(default=0, ge=0)
    data_label: str = ""
    budget_monthly: float = Field(gt=0)
    use_cash_balance: bool = True
    cash_carryover_cap_ratio: float = Field(default=0.20, gt=0, le=1.0)
    flows_rps: dict[str, float]
    regions: list[RoundRegionLoad] = Field(min_length=1)
    requirements: list[RequirementDef] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_weights_and_shares(self) -> RoundDef:
        """Exige soma de pesos = 100 e soma das frações regionais = 1,0."""
        total_weight = sum(req.weight for req in self.requirements)
        if abs(total_weight - 100.0) > 1e-6:
            raise ValueError(
                f"Rodada {self.number} ('{self.id}'): pesos somam {total_weight}, esperado 100."
            )
        total_share = sum(r.traffic_share for r in self.regions)
        if abs(total_share - 1.0) > 1e-6:
            raise ValueError(
                f"Rodada {self.number} ('{self.id}'): frações regionais somam {total_share}, "
                "esperado 1.0."
            )
        req_ids = [req.id for req in self.requirements]
        if len(req_ids) != len(set(req_ids)):
            raise ValueError(f"Rodada {self.number} ('{self.id}'): ids de requisito duplicados.")
        for flow_id, rps in self.flows_rps.items():
            if rps < 0:
                raise ValueError(f"Rodada {self.number}: tráfego negativo no fluxo '{flow_id}'.")
        return self


class ScenarioDef(StrictModel):
    """Definição pública completa de um cenário carregada de `scenario.yaml`."""

    id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    subtitle: str = Field(min_length=1)
    difficulty: Difficulty
    difficulty_label: str = Field(min_length=1)
    duration: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    situation: str = Field(min_length=1)
    currency: str = "R$"
    tags_legend: dict[str, str] = Field(default_factory=dict)
    glossary: list[GlossaryEntry] = Field(default_factory=list)
    flows: list[FlowDef] = Field(min_length=1)
    regions: list[RegionDef] = Field(min_length=1)
    components: list[ComponentDef] = Field(min_length=1)
    decisions: list[DecisionDef] = Field(min_length=1)
    rounds: list[RoundDef] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_integrity(self) -> ScenarioDef:
        """Confere referências cruzadas entre fluxos, regiões, componentes, decisões e rodadas."""
        flow_ids = {f.id for f in self.flows}
        region_ids = {r.id for r in self.regions}
        component_ids = {c.id for c in self.components}

        if len(flow_ids) != len(self.flows):
            raise ValueError("Ids de fluxo duplicados.")
        if len(region_ids) != len(self.regions):
            raise ValueError("Ids de região duplicados.")
        if len(component_ids) != len(self.components):
            raise ValueError("Ids de componente duplicados.")
        if len({d.id for d in self.decisions}) != len(self.decisions):
            raise ValueError("Ids de decisão duplicados.")

        for comp in self.components:
            for fid in comp.flows:
                if fid not in flow_ids:
                    raise ValueError(f"Componente '{comp.id}' referencia fluxo inválido '{fid}'.")

        component_owner: dict[str, str] = {}
        for dec in self.decisions:
            owned_by_dec: set[str] = set()
            for opt in dec.options:
                seen_stages: set[str] = set()
                for st in opt.stages:
                    if st.component_id not in component_ids:
                        raise ValueError(
                            f"Opção '{dec.id}.{opt.id}' referencia componente "
                            f"inválido '{st.component_id}'."
                        )
                    if st.component_id in seen_stages:
                        raise ValueError(
                            f"Opção '{dec.id}.{opt.id}' repete componente '{st.component_id}'."
                        )
                    seen_stages.add(st.component_id)
                    if (
                        st.component_id in component_owner
                        and component_owner[st.component_id] != dec.id
                    ):
                        raise ValueError(
                            f"Componente '{st.component_id}' controlado por duas decisões: "
                            f"'{component_owner[st.component_id]}' e '{dec.id}'."
                        )
                    owned_by_dec.add(st.component_id)
                    for fid in set(st.capacity) | set(st.base_latency_ms) | set(st.absorb_fraction):
                        if fid not in flow_ids:
                            raise ValueError(
                                f"Estágio '{st.component_id}' em '{dec.id}.{opt.id}' "
                                f"usa fluxo inválido '{fid}'."
                            )
                    for rid in st.region_rtt_reduction_ms:
                        if rid not in region_ids:
                            raise ValueError(
                                f"Estágio '{st.component_id}' em '{dec.id}.{opt.id}' "
                                f"usa região inválida '{rid}'."
                            )
                for rid in opt.region_rtt_reduction_ms:
                    if rid not in region_ids:
                        raise ValueError(
                            f"Opção '{dec.id}.{opt.id}' reduz RTT de região inválida '{rid}'."
                        )
            for comp_id in owned_by_dec:
                component_owner[comp_id] = dec.id

        numbers = [r.number for r in self.rounds]
        if numbers != list(range(1, len(self.rounds) + 1)):
            raise ValueError(f"Rodadas devem ser numeradas de 1 a {len(self.rounds)}.")
        if len({r.id for r in self.rounds}) != len(self.rounds):
            raise ValueError("Ids de rodada duplicados.")

        for rnd in self.rounds:
            for fid in rnd.flows_rps:
                if fid not in flow_ids:
                    raise ValueError(f"Rodada {rnd.number} referencia fluxo inválido '{fid}'.")
            missing_flows = flow_ids - set(rnd.flows_rps)
            if missing_flows:
                raise ValueError(
                    f"Rodada {rnd.number} não informou tráfego para: {sorted(missing_flows)}."
                )
            for rl in rnd.regions:
                if rl.region_id not in region_ids:
                    raise ValueError(
                        f"Rodada {rnd.number} referencia região inválida '{rl.region_id}'."
                    )
            for req in rnd.requirements:
                if req.flow_id is not None and req.flow_id not in flow_ids:
                    raise ValueError(
                        f"Requisito '{req.id}' na rodada {rnd.number} usa fluxo inválido "
                        f"'{req.flow_id}'."
                    )
                if req.region_id is not None and req.region_id not in region_ids:
                    raise ValueError(
                        f"Requisito '{req.id}' na rodada {rnd.number} usa região inválida "
                        f"'{req.region_id}'."
                    )
        return self

    def initial_choices(self) -> dict[str, str]:
        """Devolve o mapa de opções iniciais antes da rodada 1."""
        return {dec.id: dec.initial_option_id for dec in self.decisions}

    def initial_locks(self) -> dict[str, int]:
        """Devolve os contratos já vigentes antes da rodada 1."""
        return {
            dec.id: dec.initial_lock_through_round
            for dec in self.decisions
            if dec.initial_lock_through_round > 0
        }

    def option_for(self, decision_id: str, option_id: str) -> OptionDef:
        """Recupera uma opção pelo par (decisão, opção)."""
        for dec in self.decisions:
            if dec.id == decision_id:
                for opt in dec.options:
                    if opt.id == option_id:
                        return opt
        raise KeyError(f"Opção '{decision_id}.{option_id}' não encontrada.")


class ExamplePath(StrictModel):
    """Caminho pronto guardado no gabarito e exibido apenas ao final da partida."""

    id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    expected_grade: Grade
    choices_by_round: list[dict[str, str]] = Field(min_length=1)


class TradeoffComment(StrictModel):
    """Comentário editorial exibido junto aos números do motor quando a vizinha aparece."""

    round_id: str = Field(min_length=1)
    decision_id: str = Field(min_length=1)
    option_id: str | None = None
    comment: str = Field(min_length=1)


class BalanceJustification(StrictModel):
    """Exceção justificada às regras automáticas de balanceamento."""

    decision_id: str = Field(min_length=1)
    option_id: str = Field(min_length=1)
    reason: str = Field(min_length=1)


class GabaritoDef(StrictModel):
    """Dados de gabarito separados do conteúdo público do cenário."""

    scenario_id: str = Field(min_length=1)
    example_paths: list[ExamplePath] = Field(min_length=2)
    tradeoff_comments: list[TradeoffComment] = Field(default_factory=list)
    justified_mandatory_options: list[BalanceJustification] = Field(default_factory=list)
    trap_note: str = Field(min_length=1)
    structural_decision_ids: list[str] = Field(default_factory=list)


class LoadedScenario(StrictModel):
    """Par (cenário público, gabarito) validado em conjunto na subida."""

    scenario: ScenarioDef
    gabarito: GabaritoDef

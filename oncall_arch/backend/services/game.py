"""Serviço de partidas: estado da sessão, orçamento, ensaio, submissão e relatório final."""

import json
import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from oncall_arch.backend.db.database import Database
from oncall_arch.backend.db.tables import (
    ArchRoundRehearsalRow,
    ArchRoundResultRow,
    ArchSessionRow,
)
from oncall_arch.backend.domain.scenario import (
    LoadedScenario,
    RequirementDef,
    RequirementKind,
    RoundDef,
    ScenarioDef,
)
from oncall_arch.backend.errors import (
    ConflictError,
    InvalidChoiceError,
    NotFoundError,
    ProposalRejectedError,
)
from oncall_arch.backend.schemas import (
    BottleneckPayload,
    ComponentPayload,
    DecisionPayload,
    EffortItemPayload,
    ExamplePathSummaryPayload,
    FinalSummaryPayload,
    FlowPayload,
    FlowResultPayload,
    HistoryEntryPayload,
    OptionPayload,
    QuoteResponse,
    RegionPayload,
    RehearsalResponse,
    RequirementBriefPayload,
    RequirementResultPayload,
    RoundBriefPayload,
    RoundRegionPayload,
    RoundSimulationPayload,
    ScenarioSummaryResponse,
    SessionStateResponse,
    StageLoadPreviewPayload,
    StageMetricPayload,
    StagePayload,
    SubmitRoundResponse,
    TradeoffPayload,
)
from oncall_arch.backend.services.engine import (
    ContractCommitment,
    GradeScale,
    NumberFormatter,
    RoundSimulation,
    SimulationEngine,
    TradeoffAnalyzer,
    TradeoffResult,
)

MISSING_TO_ESTIMATE = [
    "Tempo de resposta por fluxo e região (use o único ensaio da rodada ou estime pela fórmula).",
    "Disponibilidade efetiva (produto das etapas ativas × cópias independentes × falhas).",
    "Nota da rodada e onde está o gargalo.",
]


class CommitmentCodec:
    """Serializa e desserializa pisos e tetos de base descontável de contratos ativos."""

    @staticmethod
    def encode(commitments: dict[str, ContractCommitment]) -> str:
        """Converte `dict[str, ContractCommitment]` em JSON."""
        raw = {
            dec_id: {"floor": c.floor, "discountable_cap": c.discountable_cap}
            for dec_id, c in commitments.items()
        }
        return json.dumps(raw)

    @staticmethod
    def decode(raw_json: str | None) -> dict[str, ContractCommitment]:
        """Lê JSON aceitando formato novo `{floor, discountable_cap}` ou legado numérico."""
        if not raw_json:
            return {}
        data = json.loads(raw_json)
        result: dict[str, ContractCommitment] = {}
        for dec_id, value in data.items():
            if isinstance(value, dict):
                result[dec_id] = ContractCommitment(
                    floor=float(value.get("floor", 0.0)),
                    discountable_cap=float(value.get("discountable_cap", 0.0)),
                )
            else:
                result[dec_id] = ContractCommitment(floor=float(value), discountable_cap=0.0)
        return result


class PayloadMapper:
    """Converte objetos puros do motor em payloads serializáveis da API."""

    @staticmethod
    def _format_req_bound(
        scenario: ScenarioDef,
        req: RequirementDef,
        value: float | None,
        applied_cash: float,
    ) -> str:
        """Formata um limite (`target` ou `zero_at`) da meta em PT-BR."""
        if req.kind == RequirementKind.BOOLEAN_TAG:
            if req.required_tag is not None:
                return scenario.tags_legend.get(req.required_tag, req.required_tag)
            assert req.forbidden_tag is not None
            return f"Sem: {scenario.tags_legend.get(req.forbidden_tag, req.forbidden_tag)}"
        assert value is not None
        if req.kind == RequirementKind.LATENCY_MAX:
            return NumberFormatter.latency(value)
        if req.kind == RequirementKind.AVAILABILITY_MIN:
            return NumberFormatter.percent(value, 2)
        if req.kind == RequirementKind.ERROR_RATE_MAX:
            return NumberFormatter.percent(value, 1)
        adjusted = value + (applied_cash if req.use_cash_balance else 0.0)
        return NumberFormatter.currency(adjusted, scenario.currency)

    @staticmethod
    def _eliminatory_note(req: RequirementDef) -> str:
        """Texto curto explicando quando o teto eliminatório entra em vigor."""
        if req.eliminatory_cap is None:
            return ""
        cap = int(round(req.eliminatory_cap))
        if req.kind == RequirementKind.ERROR_RATE_MAX and req.eliminatory_above is not None:
            pct = NumberFormatter.percent(req.eliminatory_above, 1)
            return f"Acima de {pct}, limita a {cap}. Acima de 20%, limita a 20 (colapso)."
        return f"Se descumprido, limita a nota da rodada a {cap}."

    @staticmethod
    def flows(sim: RoundSimulation) -> dict[str, FlowResultPayload]:
        """Converte fluxos calculados pelo motor em payload JSON."""
        return {
            fid: FlowResultPayload(
                flow_id=fr.flow_id,
                flow_label=fr.flow_label,
                initial_rps=fr.initial_rps,
                dropped_rps=fr.dropped_rps,
                error_rate=fr.error_rate,
                stage_latency_ms=fr.stage_latency_ms,
                region_rtt_ms=dict(fr.region_rtt_ms),
                region_latency_ms=dict(fr.region_latency_ms),
                weighted_latency_ms=fr.weighted_latency_ms,
                stages=[
                    StageMetricPayload(
                        component_id=st.component_id,
                        component_label=st.component_label,
                        flow_id=st.flow_id,
                        passthrough=st.passthrough,
                        load_in_rps=st.load_in_rps,
                        capacity_rps=st.capacity_rps,
                        utilization=st.utilization,
                        base_latency_ms=st.base_latency_ms,
                        stage_latency_ms=st.stage_latency_ms,
                        absorb_fraction=st.absorb_fraction,
                        dropped_rps=st.dropped_rps,
                        saturated=st.saturated,
                        stage_availability=st.stage_availability,
                        replicas=st.replicas,
                    )
                    for st in fr.stages
                ],
            )
            for fid, fr in sim.flows.items()
        }

    @staticmethod
    def round_brief(
        scenario: ScenarioDef, round_def: RoundDef, cash_balance: float
    ) -> RoundBriefPayload:
        """Monta o resumo público da rodada atual."""
        region_labels = {r.id: r.label for r in scenario.regions}
        applied_cash, cash_cap_amount = SimulationEngine.compute_applied_cash(
            round_def, cash_balance
        )
        effective_budget = round(round_def.budget_monthly + applied_cash, 0)
        return RoundBriefPayload(
            number=round_def.number,
            id=round_def.id,
            title=round_def.title,
            briefing=round_def.briefing,
            change_summary=round_def.change_summary,
            effort_limit=round_def.effort_limit,
            data_level=round_def.data_level,
            data_label=round_def.data_label,
            budget_monthly=round_def.budget_monthly,
            use_cash_balance=round_def.use_cash_balance,
            cash_carryover_cap_ratio=round_def.cash_carryover_cap_ratio,
            applied_cash=applied_cash,
            cash_cap_amount=cash_cap_amount,
            effective_budget=effective_budget,
            flows_rps=dict(round_def.flows_rps),
            regions=[
                RoundRegionPayload(
                    region_id=rl.region_id,
                    region_label=region_labels[rl.region_id],
                    traffic_share=rl.traffic_share,
                    rtt_ms=rl.rtt_ms,
                )
                for rl in round_def.regions
            ],
            requirements=[
                RequirementBriefPayload(
                    id=req.id,
                    kind=req.kind,
                    label=req.label,
                    description=req.description,
                    weight=req.weight,
                    flow_id=req.flow_id,
                    region_id=req.region_id,
                    target_display=PayloadMapper._format_req_bound(
                        scenario, req, req.target, applied_cash
                    ),
                    zero_at_display=PayloadMapper._format_req_bound(
                        scenario, req, req.zero_at, applied_cash
                    ),
                    use_cash_balance=req.use_cash_balance,
                    required_tag=req.required_tag,
                    forbidden_tag=req.forbidden_tag,
                    eliminatory_cap=req.eliminatory_cap,
                    eliminatory_note=PayloadMapper._eliminatory_note(req),
                )
                for req in round_def.requirements
            ],
        )

    @staticmethod
    def simulation(sim: RoundSimulation) -> RoundSimulationPayload:
        """Converte `RoundSimulation` em payload JSON."""
        return RoundSimulationPayload(
            round_number=sim.round_number,
            round_id=sim.round_id,
            round_title=sim.round_title,
            raw_score=sim.raw_score,
            score=sim.score,
            capped_by=sim.capped_by,
            grade=sim.grade,
            calculated_cost=sim.calculated_cost,
            committed_floor=sim.committed_floor,
            monthly_cost=sim.monthly_cost,
            budget_monthly=sim.budget_monthly,
            cash_balance_before=sim.cash_balance_before,
            applied_cash=sim.applied_cash,
            cash_cap_amount=sim.cash_cap_amount,
            cash_delta=sim.cash_delta,
            cash_balance_after=sim.cash_balance_after,
            effective_budget=sim.effective_budget,
            effort_used=sim.effort_used,
            effort_limit=sim.effort_limit,
            infra_availability=sim.infra_availability,
            saturation_error_rate=sim.saturation_error_rate,
            effective_availability=sim.effective_availability,
            flows=PayloadMapper.flows(sim),
            region_rtt_ms=dict(sim.region_rtt_ms),
            requirements=[
                RequirementResultPayload(
                    id=req.id,
                    kind=req.kind,
                    label=req.label,
                    description=req.description,
                    weight=req.weight,
                    earned_points=req.earned_points,
                    ratio=req.ratio,
                    met=req.met,
                    eliminatory_cap=req.eliminatory_cap,
                    eliminatory_triggered=req.eliminatory_triggered,
                    target_display=req.target_display,
                    actual_display=req.actual_display,
                    actual_value=req.actual_value,
                    target_value=req.target_value,
                    unit=req.unit,
                )
                for req in sim.requirements
            ],
            bottleneck=(
                BottleneckPayload(
                    component_id=sim.bottleneck.component_id,
                    component_label=sim.bottleneck.component_label,
                    flow_id=sim.bottleneck.flow_id,
                    flow_label=sim.bottleneck.flow_label,
                    utilization=sim.bottleneck.utilization,
                    stage_latency_ms=sim.bottleneck.stage_latency_ms,
                    dropped_rps=sim.bottleneck.dropped_rps,
                    saturated=sim.bottleneck.saturated,
                )
                if sim.bottleneck is not None
                else None
            ),
            active_tags=list(sim.active_tags),
            new_locks=dict(sim.new_locks),
            new_commitments={k: v.floor for k, v in sim.new_commitments.items()},
        )

    @staticmethod
    def tradeoff(tradeoff: TradeoffResult) -> TradeoffPayload:
        """Converte `TradeoffResult` em payload JSON sem expor nota da alternativa."""
        return TradeoffPayload(
            available=tradeoff.available,
            has_better_neighbor=tradeoff.has_better_neighbor,
            headline=tradeoff.headline,
            summary=tradeoff.summary,
            decision_id=tradeoff.decision_id,
            decision_title=tradeoff.decision_title,
            from_option_id=tradeoff.from_option_id,
            from_option_label=tradeoff.from_option_label,
            to_option_id=tradeoff.to_option_id,
            to_option_label=tradeoff.to_option_label,
            cost_from=tradeoff.cost_from,
            cost_to=tradeoff.cost_to,
            cost_delta=tradeoff.cost_delta,
            latency_flow_label=tradeoff.latency_flow_label,
            latency_from_ms=tradeoff.latency_from_ms,
            latency_to_ms=tradeoff.latency_to_ms,
            latency_delta_ms=tradeoff.latency_delta_ms,
            availability_from=tradeoff.availability_from,
            availability_to=tradeoff.availability_to,
            contract_rounds=tradeoff.contract_rounds,
            contract_floor=tradeoff.contract_floor,
            effort_used=tradeoff.effort_used,
            editorial_comment=tradeoff.editorial_comment,
        )


class GameService:
    """Orquestra partidas do OnCall Arch com persistência, ensaio único e isolamento."""

    def __init__(self, scenarios: dict[str, LoadedScenario], database: Database) -> None:
        """Recebe cenários validados e conexão com o banco."""
        self.scenarios = scenarios
        self.database = database

    def list_scenarios(self) -> list[ScenarioSummaryResponse]:
        """Lista pública de cenários disponíveis para a tela inicial."""
        return [
            ScenarioSummaryResponse(
                id=loaded.scenario.id,
                title=loaded.scenario.title,
                subtitle=loaded.scenario.subtitle,
                difficulty=loaded.scenario.difficulty,
                difficulty_label=loaded.scenario.difficulty_label,
                duration=loaded.scenario.duration,
                summary=loaded.scenario.summary,
                round_count=len(loaded.scenario.rounds),
                decision_count=len(loaded.scenario.decisions),
            )
            for loaded in self.scenarios.values()
        ]

    def create_session(self, scenario_id: str) -> str:
        """Abre uma nova partida para o cenário informado."""
        if scenario_id not in self.scenarios:
            raise NotFoundError("Cenário não encontrado.")
        session_id = uuid.uuid7().hex
        with self.database.session() as db:
            db.add(ArchSessionRow(id=session_id, scenario_id=scenario_id))
            db.commit()
        return session_id

    def _load_session_and_rows(
        self, session_id: str
    ) -> tuple[
        ArchSessionRow,
        LoadedScenario,
        list[ArchRoundResultRow],
        list[ArchRoundRehearsalRow],
    ]:
        """Carrega sessão, cenário, rodadas concluídas e ensaios persistidos."""
        with self.database.session() as db:
            row = db.get(ArchSessionRow, session_id)
            if row is None:
                raise NotFoundError("Partida não encontrada.")
            history = list(
                db.scalars(
                    select(ArchRoundResultRow)
                    .where(ArchRoundResultRow.session_id == session_id)
                    .order_by(ArchRoundResultRow.round_number)
                )
            )
            rehearsals = list(
                db.scalars(
                    select(ArchRoundRehearsalRow)
                    .where(ArchRoundRehearsalRow.session_id == session_id)
                    .order_by(ArchRoundRehearsalRow.round_number)
                )
            )
        loaded = self.scenarios.get(row.scenario_id)
        if loaded is None:
            raise NotFoundError("Cenário desta partida não está mais disponível.")
        return row, loaded, history, rehearsals

    @staticmethod
    def _current_state_from_history(
        scenario: ScenarioDef,
        history_rows: list[ArchRoundResultRow],
    ) -> tuple[
        dict[str, str],
        dict[str, int],
        dict[str, ContractCommitment],
        float,
        int,
        list[str],
    ]:
        """Reconstrói escolhas, travas, compromissos, saldo e avisos da próxima rodada."""
        if not history_rows:
            return (
                scenario.initial_choices(),
                scenario.initial_locks(),
                {},
                0.0,
                1,
                [],
            )
        last = history_rows[-1]
        prev_choices: dict[str, str] = json.loads(last.choices_json)
        prev_locks: dict[str, int] = json.loads(last.locks_json)
        prev_commitments = CommitmentCodec.decode(last.commitments_json)
        cash_balance = float(last.cash_balance_after)
        next_round_number = len(history_rows) + 1
        if next_round_number > len(scenario.rounds):
            return prev_choices, {}, {}, cash_balance, next_round_number, []
        choices, locks, commitments, notices = SimulationEngine.advance_round_state(
            scenario, next_round_number, prev_choices, prev_locks, prev_commitments
        )
        return choices, locks, commitments, cash_balance, next_round_number, notices

    @staticmethod
    def _validate_choices(scenario: ScenarioDef, choices: dict[str, str]) -> None:
        """Valida que todas as decisões do cenário foram respondidas com opções válidas."""
        expected = {d.id for d in scenario.decisions}
        given = set(choices.keys())
        if expected != given:
            missing = sorted(expected - given)
            extra = sorted(given - expected)
            parts: list[str] = []
            if missing:
                parts.append(f"faltam {len(missing)} decisões")
            if extra:
                parts.append(f"{len(extra)} decisões desconhecidas")
            raise InvalidChoiceError("Escolhas inválidas: " + "; ".join(parts) + ".")
        for dec in scenario.decisions:
            valid_opts = {o.id for o in dec.options}
            if choices[dec.id] not in valid_opts:
                raise InvalidChoiceError(f"Opção inválida para a decisão '{dec.id}'.")

    @staticmethod
    def _build_final_summary(
        loaded: LoadedScenario, history: list[ArchRoundResultRow]
    ) -> FinalSummaryPayload:
        """Monta o relatório final sem expor a sequência de escolhas dos exemplos."""
        scenario = loaded.scenario
        gabarito = loaded.gabarito
        parsed_scores = [json.loads(r.result_json)["score"] for r in history]
        final_score = round(sum(parsed_scores) / len(parsed_scores), 1)
        final_cash = history[-1].cash_balance_after if history else 0.0

        example_summaries: list[ExamplePathSummaryPayload] = []
        for ex in gabarito.example_paths:
            cur_choices = scenario.initial_choices()
            cur_locks = scenario.initial_locks()
            cur_commitments: dict[str, ContractCommitment] = {}
            cash = 0.0
            r_scores: list[float] = []
            for rnd, chosen in zip(scenario.rounds, ex.choices_by_round, strict=True):
                cur_choices, cur_locks, cur_commitments, _ = SimulationEngine.advance_round_state(
                    scenario, rnd.number, cur_choices, cur_locks, cur_commitments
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
                r_scores.append(sim.score)
                cur_choices = chosen
                cur_locks = sim.new_locks
                cur_commitments = sim.new_commitments
                cash = sim.cash_balance_after
            ex_final = round(sum(r_scores) / len(r_scores), 1)
            example_summaries.append(
                ExamplePathSummaryPayload(
                    id=ex.id,
                    title=ex.title,
                    summary=ex.summary,
                    final_score=ex_final,
                    grade=GradeScale.from_score(ex_final),
                )
            )

        return FinalSummaryPayload(
            final_score=final_score,
            grade=GradeScale.from_score(final_score),
            total_rounds=len(scenario.rounds),
            final_cash_balance=round(final_cash, 0),
            trap_note=gabarito.trap_note,
            example_paths=example_summaries,
        )

    @staticmethod
    def _assemble_state(
        session_row: ArchSessionRow,
        loaded: LoadedScenario,
        history_rows: list[ArchRoundResultRow],
        rehearsal_rows: list[ArchRoundRehearsalRow],
    ) -> SessionStateResponse:
        """Monta o estado público completo da partida sem vazar rodadas futuras."""
        scenario = loaded.scenario
        (
            cur_choices,
            active_locks,
            active_commitments,
            cash_balance,
            next_round_number,
            expired_notices,
        ) = GameService._current_state_from_history(scenario, history_rows)

        total_rounds = len(scenario.rounds)
        finished = next_round_number > total_rounds
        current_round_def = None if finished else scenario.rounds[next_round_number - 1]
        data_level = current_round_def.data_level if current_round_def is not None else 0
        _, _, _, committed_floor, cur_monthly_cost, disc_cap = SimulationEngine.compute_cost(
            scenario, cur_choices, active_commitments
        )

        current_rehearsal: RehearsalResponse | None = None
        if not finished:
            for reh in rehearsal_rows:
                if reh.round_number == next_round_number:
                    current_rehearsal = RehearsalResponse.model_validate_json(reh.rehearsal_json)
                    break

        decisions_payload: list[DecisionPayload] = []
        for dec in scenario.decisions:
            cur_opt_id = cur_choices[dec.id]
            locked_through = active_locks.get(dec.id)
            opts_payload: list[OptionPayload] = []
            for opt in dec.options:
                base_eff, data_extra, total_eff = SimulationEngine.compute_effort_for_option(
                    cur_opt_id, opt, data_level
                )
                exceeds_end = False
                disabled_reason = ""
                if (
                    not finished
                    and opt.id != cur_opt_id
                    and opt.contract_rounds > 1
                    and next_round_number + opt.contract_rounds - 1 > total_rounds
                ):
                    exceeds_end = True
                    disabled_reason = (
                        f"Prazo de {opt.contract_rounds} rodadas passa do fim do jogo "
                        f"(rodada {total_rounds})."
                    )
                opts_payload.append(
                    OptionPayload(
                        id=opt.id,
                        label=opt.label,
                        summary=opt.summary,
                        badge=opt.badge,
                        monthly_cost=opt.monthly_cost,
                        cost_multiplier=opt.cost_multiplier,
                        discountable=opt.discountable,
                        contract_rounds=opt.contract_rounds,
                        commit_floor_ratio=opt.commit_floor_ratio,
                        auto_revert_to_initial=opt.auto_revert_to_initial,
                        remove_reason=opt.remove_reason,
                        effort_to_adopt=opt.effort_to_adopt,
                        effort_per_data_level=opt.effort_per_data_level,
                        base_effort_from_current=base_eff,
                        data_extra_from_current=data_extra,
                        total_effort_from_current=total_eff,
                        is_current=opt.id == cur_opt_id,
                        exceeds_game_end=exceeds_end,
                        disabled_reason=disabled_reason,
                        tags=list(opt.tags),
                        tag_labels=dict(opt.tag_labels),
                        region_rtt_reduction_ms=dict(opt.region_rtt_reduction_ms),
                        stages=[
                            StagePayload(
                                component_id=st.component_id,
                                passthrough=st.passthrough,
                                capacity=dict(st.capacity),
                                base_latency_ms=dict(st.base_latency_ms),
                                latency_cap_ms=st.latency_cap_ms,
                                availability=st.availability,
                                replicas=st.replicas,
                                absorb_fraction=dict(st.absorb_fraction),
                                region_rtt_reduction_ms=dict(st.region_rtt_reduction_ms),
                                note=st.note,
                            )
                            for st in opt.stages
                        ],
                    )
                )
            decisions_payload.append(
                DecisionPayload(
                    id=dec.id,
                    title=dec.title,
                    description=dec.description,
                    structural=dec.structural,
                    current_option_id=cur_opt_id,
                    is_locked=locked_through is not None,
                    locked_through_round=locked_through,
                    options=opts_payload,
                )
            )

        history_payload = [
            HistoryEntryPayload(
                round_number=h.round_number,
                round_id=h.round_id,
                choices=json.loads(h.choices_json),
                result=RoundSimulationPayload.model_validate_json(h.result_json),
                tradeoff=TradeoffPayload.model_validate_json(h.tradeoff_json),
            )
            for h in history_rows
        ]

        return SessionStateResponse(
            session_id=session_row.id,
            scenario_id=scenario.id,
            scenario_title=scenario.title,
            scenario_subtitle=scenario.subtitle,
            difficulty=scenario.difficulty,
            difficulty_label=scenario.difficulty_label,
            situation=scenario.situation,
            currency=scenario.currency,
            total_rounds=total_rounds,
            current_round_number=total_rounds if finished else next_round_number,
            finished=finished,
            cash_balance=round(cash_balance, 0),
            current_monthly_cost=cur_monthly_cost,
            current_choices=cur_choices,
            current_locks=active_locks,
            current_commitments={k: v.floor for k, v in active_commitments.items()},
            committed_floor=committed_floor,
            discountable_cap=disc_cap,
            expired_notices=expired_notices,
            current_rehearsal=current_rehearsal,
            tags_legend=dict(scenario.tags_legend),
            glossary=list(scenario.glossary),
            flows=[
                FlowPayload(id=f.id, label=f.label, description=f.description, order=f.order)
                for f in sorted(scenario.flows, key=lambda x: x.order)
            ],
            regions=[RegionPayload(id=r.id, label=r.label) for r in scenario.regions],
            components=[
                ComponentPayload(
                    id=c.id,
                    label=c.label,
                    description=c.description,
                    flows=list(c.flows),
                    order=c.order,
                    diagram_role=c.diagram_role,
                )
                for c in sorted(scenario.components, key=lambda x: x.order)
            ],
            decisions=decisions_payload,
            current_round=(
                PayloadMapper.round_brief(scenario, current_round_def, cash_balance)
                if current_round_def is not None
                else None
            ),
            history=history_payload,
            final_summary=(
                GameService._build_final_summary(loaded, history_rows) if finished else None
            ),
        )

    def get_session(self, session_id: str) -> SessionStateResponse:
        """Retorna o estado atual da partida sem expor rodadas futuras nem gabarito."""
        row, loaded, history, rehearsals = self._load_session_and_rows(session_id)
        return self._assemble_state(row, loaded, history, rehearsals)

    def quote(self, session_id: str, choices: dict[str, str]) -> QuoteResponse:
        """Calcula custo, piso ativo/proposto, saldo aplicado, esforço e carga/uso ao vivo."""
        _, loaded, history, _ = self._load_session_and_rows(session_id)
        scenario = loaded.scenario
        (
            cur_choices,
            cur_locks,
            cur_commitments,
            cash_balance,
            next_round_number,
            _,
        ) = self._current_state_from_history(scenario, history)
        if next_round_number > len(scenario.rounds):
            raise ConflictError("Esta partida já foi concluída.")
        self._validate_choices(scenario, choices)

        round_def = scenario.rounds[next_round_number - 1]
        q = SimulationEngine.quote(
            scenario=scenario,
            round_def=round_def,
            current_choices=cur_choices,
            current_locks=cur_locks,
            cash_balance=cash_balance,
            proposed_choices=choices,
            current_commitments=cur_commitments,
        )
        return QuoteResponse(
            base_cost=q.base_cost,
            discount_amount=q.discount_amount,
            calculated_cost=q.calculated_cost,
            committed_floor=q.committed_floor,
            proposed_contract_floor=q.proposed_contract_floor,
            proposed_contract_end_round=q.proposed_contract_end_round,
            proposed_contract_label=q.proposed_contract_label,
            discountable_cap=q.discountable_cap,
            monthly_cost=q.monthly_cost,
            cost_multiplier=q.cost_multiplier,
            budget_monthly=q.budget_monthly,
            cash_balance=q.cash_balance,
            applied_cash=q.applied_cash,
            cash_cap_amount=q.cash_cap_amount,
            effective_budget=q.effective_budget,
            effort_used=q.effort_used,
            effort_limit=q.effort_limit,
            effort_breakdown=[
                EffortItemPayload(
                    decision_id=item.decision_id,
                    decision_title=item.decision_title,
                    from_option_id=item.from_option_id,
                    from_option_label=item.from_option_label,
                    to_option_id=item.to_option_id,
                    to_option_label=item.to_option_label,
                    base_effort=item.base_effort,
                    data_extra=item.data_extra,
                    total_effort=item.total_effort,
                )
                for item in q.effort_breakdown
            ],
            stage_loads=[
                StageLoadPreviewPayload(
                    flow_id=sl.flow_id,
                    flow_label=sl.flow_label,
                    component_id=sl.component_id,
                    component_label=sl.component_label,
                    passthrough=sl.passthrough,
                    load_in_rps=sl.load_in_rps,
                    capacity_rps=sl.capacity_rps,
                    utilization=sl.utilization,
                    absorb_fraction=sl.absorb_fraction,
                    dropped_rps=sl.dropped_rps,
                    saturated=sl.saturated,
                )
                for sl in q.stage_loads
            ],
            violations=q.violations,
            is_valid=q.is_valid,
            active_tags=list(q.active_tags),
            cost_target_effective=q.cost_target_effective,
            cost_zero_at_effective=q.cost_zero_at_effective,
            exceeds_cost_target=q.exceeds_cost_target,
            exceeds_cost_zero_at=q.exceeds_cost_zero_at,
            missing_to_estimate=list(MISSING_TO_ESTIMATE),
        )

    def rehearse_round(
        self, session_id: str, round_number: int, choices: dict[str, str]
    ) -> RehearsalResponse:
        """Executa o único ensaio da rodada atual sem devolver nota nem veredito de metas."""
        _, loaded, history, rehearsals = self._load_session_and_rows(session_id)
        scenario = loaded.scenario
        (
            cur_choices,
            cur_locks,
            cur_commitments,
            cash_balance,
            next_round_number,
            _,
        ) = self._current_state_from_history(scenario, history)

        if round_number < 1 or round_number > len(scenario.rounds):
            raise NotFoundError("Rodada inexistente neste cenário.")
        if round_number < next_round_number:
            raise ConflictError(f"A rodada {round_number} já foi jogada nesta partida.")
        if round_number > next_round_number:
            raise ConflictError(
                f"Ainda não é possível ensaiar a rodada {round_number}. "
                f"A rodada atual é a {next_round_number}."
            )
        if any(r.round_number == round_number for r in rehearsals):
            raise ConflictError(f"Você já usou o ensaio da rodada {round_number}.")

        self._validate_choices(scenario, choices)
        round_def = scenario.rounds[round_number - 1]
        quote = SimulationEngine.quote(
            scenario=scenario,
            round_def=round_def,
            current_choices=cur_choices,
            current_locks=cur_locks,
            cash_balance=cash_balance,
            proposed_choices=choices,
            current_commitments=cur_commitments,
        )
        if not quote.is_valid:
            raise InvalidChoiceError(" ".join(quote.violations))

        sim = SimulationEngine.simulate(
            scenario=scenario,
            round_def=round_def,
            choices=choices,
            current_choices=cur_choices,
            current_locks=cur_locks,
            cash_balance_before=cash_balance,
            current_commitments=cur_commitments,
        )
        payload = RehearsalResponse(
            round_number=round_number,
            choices=dict(choices),
            calculated_cost=sim.calculated_cost,
            committed_floor=sim.committed_floor,
            monthly_cost=sim.monthly_cost,
            infra_availability=sim.infra_availability,
            saturation_error_rate=sim.saturation_error_rate,
            effective_availability=sim.effective_availability,
            active_tags=list(sim.active_tags),
            flows=PayloadMapper.flows(sim),
        )
        row = ArchRoundRehearsalRow(
            session_id=session_id,
            round_number=round_number,
            choices_json=json.dumps(choices),
            rehearsal_json=payload.model_dump_json(),
        )
        with self.database.session() as db:
            stmt = select(ArchSessionRow).where(ArchSessionRow.id == session_id)
            if self.database.schema is not None:
                stmt = stmt.with_for_update()
            if db.scalars(stmt).first() is None:
                raise NotFoundError("Partida não encontrada.")
            db.add(row)
            try:
                db.commit()
            except IntegrityError as exc:
                db.rollback()
                raise ConflictError(f"Você já usou o ensaio da rodada {round_number}.") from exc
        return payload

    def submit_round(
        self, session_id: str, round_number: int, choices: dict[str, str]
    ) -> SubmitRoundResponse:
        """Aplica as escolhas da rodada atual, salva o resultado e devolve o trade-off."""
        session_row, loaded, history, rehearsals = self._load_session_and_rows(session_id)
        scenario = loaded.scenario
        (
            cur_choices,
            cur_locks,
            cur_commitments,
            cash_balance,
            next_round_number,
            expired_notices,
        ) = self._current_state_from_history(scenario, history)

        if round_number < 1 or round_number > len(scenario.rounds):
            raise NotFoundError("Rodada inexistente neste cenário.")
        if round_number < next_round_number:
            raise ConflictError(f"A rodada {round_number} já foi jogada nesta partida.")
        if round_number > next_round_number:
            raise ConflictError(
                f"Ainda não é possível jogar a rodada {round_number}. "
                f"A rodada atual é a {next_round_number}."
            )

        self._validate_choices(scenario, choices)

        round_def = scenario.rounds[round_number - 1]
        quote = SimulationEngine.quote(
            scenario=scenario,
            round_def=round_def,
            current_choices=cur_choices,
            current_locks=cur_locks,
            cash_balance=cash_balance,
            proposed_choices=choices,
            current_commitments=cur_commitments,
        )
        if not quote.is_valid:
            raise ProposalRejectedError(" ".join(quote.violations))

        sim = SimulationEngine.simulate(
            scenario=scenario,
            round_def=round_def,
            choices=choices,
            current_choices=cur_choices,
            current_locks=cur_locks,
            cash_balance_before=cash_balance,
            current_commitments=cur_commitments,
        )
        tradeoff = TradeoffAnalyzer.analyze(
            scenario=scenario,
            gabarito=loaded.gabarito,
            round_def=round_def,
            submitted_choices=choices,
            previous_choices=cur_choices,
            previous_locks=cur_locks,
            cash_balance_before=cash_balance,
            submitted_sim=sim,
            previous_commitments=cur_commitments,
        )

        result_payload = PayloadMapper.simulation(sim)
        tradeoff_payload = PayloadMapper.tradeoff(tradeoff)

        new_row = ArchRoundResultRow(
            session_id=session_id,
            round_number=round_number,
            round_id=round_def.id,
            choices_json=json.dumps(choices),
            result_json=result_payload.model_dump_json(),
            tradeoff_json=tradeoff_payload.model_dump_json(),
            cash_balance_after=sim.cash_balance_after,
            locks_json=json.dumps(sim.new_locks),
            commitments_json=CommitmentCodec.encode(sim.new_commitments),
            expired_notices_json=json.dumps(expired_notices),
        )
        with self.database.session() as db:
            stmt = select(ArchSessionRow).where(ArchSessionRow.id == session_id)
            if self.database.schema is not None:
                stmt = stmt.with_for_update()
            if db.scalars(stmt).first() is None:
                raise NotFoundError("Partida não encontrada.")
            db.add(new_row)
            try:
                db.commit()
            except IntegrityError as exc:
                db.rollback()
                raise ConflictError(
                    f"A rodada {round_number} já foi jogada nesta partida."
                ) from exc

        updated_history = [*history, new_row]
        state_response = self._assemble_state(session_row, loaded, updated_history, rehearsals)
        return SubmitRoundResponse(
            result=result_payload,
            tradeoff=tradeoff_payload,
            session=state_response,
        )

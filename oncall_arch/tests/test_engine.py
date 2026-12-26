"""Testes de contas à mão, contratos, teto de desconto, arredondamento, marcadores e saldo."""

from pathlib import Path

import pytest

from oncall_arch.backend.domain.scenario import Grade, RequirementKind
from oncall_arch.backend.services.engine import (
    GradeScale,
    NumberFormatter,
    SimulationEngine,
    TradeoffAnalyzer,
)
from oncall_arch.backend.services.scenario_loader import ScenarioLoader, ScenarioLoadError


def _load(scenario_id: str):
    """Carrega um cenário validado para testar contas reais do motor."""
    return ScenarioLoader.load_all(Path("oncall_arch/scenarios"))[scenario_id]


def test_hand_calculated_round_one_entregai():
    sc = _load("entregai").scenario
    r1 = sc.rounds[0]
    choices = sc.initial_choices()
    sim = SimulationEngine.simulate(sc, r1, choices, choices, {}, 0.0, {})
    assert sim.monthly_cost == 9500.0
    assert sim.flows["read"].weighted_latency_ms == pytest.approx(375.9, abs=0.4)
    assert sim.flows["write"].weighted_latency_ms == pytest.approx(253.8, abs=0.4)
    assert sim.infra_availability == pytest.approx(0.9984 * 0.993 * 0.99, abs=1e-4)
    assert sim.score < 75.0


def test_edge_rtt_reduction_applies_only_to_served_flows():
    sc = _load("bilheteria").scenario
    r3 = sc.rounds[2]
    choices = sc.initial_choices()
    choices["app_tier"] = "medium"
    choices["db_shape"] = "primary_replica"
    choices["edge"] = "smart"
    choices["regions"] = "br_only"

    sim = SimulationEngine.simulate(sc, r3, choices, choices, {}, 0.0, {})
    assert sim.flows["browse"].region_rtt_ms["pt"] == pytest.approx(85.0, abs=0.1)
    assert sim.flows["reserve"].region_rtt_ms["pt"] == pytest.approx(195.0, abs=0.1)


def test_contract_floor_discount_cap_and_auto_revert():
    sc = _load("entregai").scenario
    r1 = sc.rounds[0]
    cur = sc.initial_choices()
    signed = dict(cur)
    signed["app_tier"] = "medium"  # 10.500 + 5.500 db = 16.000 descontável
    signed["billing"] = "reserve_2"  # -20% -> 12.800

    sim1 = SimulationEngine.simulate(sc, r1, signed, cur, {}, 0.0, {})
    expected_floor = 12800.0
    assert sim1.calculated_cost == expected_floor
    assert sim1.new_commitments["billing"].floor == expected_floor
    assert sim1.new_commitments["billing"].discountable_cap == 16000.0

    # Na R2, encolher para small mantém o piso de 12.800.
    shrunk = dict(signed)
    shrunk["app_tier"] = "small"
    r2 = sc.rounds[1]
    q_shrunk = SimulationEngine.quote(
        sc, r2, signed, sim1.new_locks, 0.0, shrunk, sim1.new_commitments
    )
    assert q_shrunk.committed_floor == expected_floor
    assert q_shrunk.monthly_cost == expected_floor

    # Na R2, crescer acima da base assinada (16.000) cobra o excesso SEM desconto!
    grown = dict(signed)
    grown["db_shape"] = "replicas"  # 10.500 + 16.500 = 27.000 descontável (+11.000 excesso)
    q_grown = SimulationEngine.quote(
        sc, r2, signed, sim1.new_locks, 0.0, grown, sim1.new_commitments
    )
    # 16.000 * 0.8 + 11.000 = 12.800 + 11.000 = 23.800 (não 27.000 * 0.8 = 21.600!)
    assert q_grown.calculated_cost == 23800.0
    assert q_grown.monthly_cost == 23800.0

    # Ao abrir R3, contrato venceu e volta para on_demand com aviso.
    r3_choices, r3_locks, r3_comms, notices = SimulationEngine.advance_round_state(
        sc, 3, shrunk, sim1.new_locks, sim1.new_commitments
    )
    assert r3_choices["billing"] == "on_demand"
    assert "billing" not in r3_locks
    assert "billing" not in r3_comms
    assert len(notices) == 1


def test_contract_exceeding_game_end_is_blocked():
    sc = _load("entregai").scenario
    r5 = sc.rounds[4]  # última rodada (5/5)
    cur = sc.initial_choices()
    bad = dict(cur)
    bad["billing"] = "reserve_3"
    q = SimulationEngine.quote(sc, r5, cur, {}, 0.0, bad, {})
    assert q.is_valid is False
    assert any("fim do jogo" in v for v in q.violations)


def test_quote_exposes_proposed_contract_floor_before_signing():
    sc = _load("entregai").scenario
    r1 = sc.rounds[0]
    cur = sc.initial_choices()
    proposed = dict(cur)
    proposed["billing"] = "reserve_2"
    q = SimulationEngine.quote(sc, r1, cur, {}, 0.0, proposed, {})
    assert q.proposed_contract_floor == round((4000 + 5500) * 0.8, 0)
    assert q.proposed_contract_end_round == 2
    assert q.proposed_contract_label == "Reservado (−20%)"


def test_cash_carryover_cap_is_symmetric():
    sc = _load("entregai").scenario
    r4 = sc.rounds[3]  # orçamento 21.000, teto 20% = 4.200
    applied_pos, cap = SimulationEngine.compute_applied_cash(r4, 15000.0)
    assert cap == 4200.0
    assert applied_pos == 4200.0

    applied_neg, _ = SimulationEngine.compute_applied_cash(r4, -89500.0)
    assert applied_neg == -4200.0


def test_directional_rounding_never_masks_missed_target():
    assert NumberFormatter.availability(0.989999) == "98,99%"
    assert NumberFormatter.availability(0.999999) == "99,99%"
    assert NumberFormatter.availability(0.990000) == "99,00%"
    assert NumberFormatter.latency(110.1) == "111 ms"
    assert NumberFormatter.latency(110.0) == "110 ms"
    assert NumberFormatter.error_rate(0.0001) == "0,1%"
    assert NumberFormatter.error_rate(0.0) == "0,0%"


def test_manual_numbers_in_scenario_text_are_rejected():
    sc = _load("entregai").scenario
    data = sc.model_dump()
    data["rounds"][0]["briefing"] = "Orçamento de R$ 99.999."
    bad_sc = sc.model_validate(data)
    with pytest.raises(ScenarioLoadError, match="R\\$"):
        ScenarioLoader._format_scenario_texts(bad_sc)

    def _blank_texts(base_data):
        """Remove textos já renderizados para isolar um único campo inválido."""
        for rnd in base_data["rounds"]:
            rnd["title"] = "Teste"
            rnd["briefing"] = "Texto neutro."
            rnd["change_summary"] = "Resumo neutro."

    data2 = sc.model_dump()
    _blank_texts(data2)
    data2["rounds"][0]["change_summary"] = "Carga subiu para 500/s."
    with pytest.raises(ScenarioLoadError, match="/s"):
        ScenarioLoader._format_scenario_texts(sc.model_validate(data2))

    data3 = sc.model_dump()
    _blank_texts(data3)
    data3["rounds"][0]["briefing"] = "Disponibilidade mínima de 99,4%."
    with pytest.raises(ScenarioLoadError, match="%"):
        ScenarioLoader._format_scenario_texts(sc.model_validate(data3))

    data4 = sc.model_dump()
    _blank_texts(data4)
    data4["rounds"][0]["title"] = "Meta de 120 ms"
    with pytest.raises(ScenarioLoadError, match="ms"):
        ScenarioLoader._format_scenario_texts(sc.model_validate(data4))


def test_every_round_measures_availability_all_flows_and_caps_cost_weight():
    for sid in ("entregai", "bilheteria"):
        sc = _load(sid).scenario
        flow_ids = {f.id for f in sc.flows}
        for rnd in sc.rounds:
            assert any(r.kind == RequirementKind.AVAILABILITY_MIN for r in rnd.requirements), (
                f"{sid} R{rnd.number} sem requisito de disponibilidade"
            )
            lat_flows = {
                r.flow_id for r in rnd.requirements if r.kind == RequirementKind.LATENCY_MAX
            }
            assert flow_ids.issubset(lat_flows), (
                f"{sid} R{rnd.number} não mede tempo de todos os fluxos: {lat_flows}"
            )
            for req in rnd.requirements:
                if req.kind == RequirementKind.COST_MAX:
                    assert req.weight <= 50.0, (
                        f"{sid} R{rnd.number}: peso de custo {req.weight} passa de 50"
                    )


def test_eliminatory_requirement_caps_round_score():
    sc = _load("bilheteria").scenario
    r2 = sc.rounds[1]
    choices = sc.initial_choices()
    choices["app_tier"] = "medium"
    choices["db_shape"] = "sharded"
    choices["cache"] = "aggressive"
    choices["async_work"] = "queue_issue"
    choices["billing"] = "reserve_3"

    sim = SimulationEngine.simulate(sc, r2, choices, choices, {}, 0.0, {})
    assert sim.raw_score > 50.0
    assert sim.score == 50.0
    assert sim.capped_by == "Consistência forte de assentos"


def test_tradeoff_never_exposes_score_and_cites_contract_terms():
    loaded = _load("entregai")
    sc = loaded.scenario
    r1 = sc.rounds[0]
    cur = sc.initial_choices()
    sim = SimulationEngine.simulate(sc, r1, cur, cur, {}, 0.0, {})
    tr = TradeoffAnalyzer.analyze(sc, loaded.gabarito, r1, cur, cur, {}, 0.0, sim, {})
    assert tr.available is True
    assert "nota" not in tr.headline.lower()
    assert "nota" not in tr.summary.lower()
    assert "alternativa válida" not in tr.headline.lower()
    if tr.contract_rounds is not None and tr.contract_rounds > 1:
        assert "fidelidade" in tr.summary.lower()
        assert "piso" in tr.summary.lower()


def test_collapse_error_rate_caps_round_at_20():
    sc = _load("entregai").scenario
    r4 = sc.rounds[3]
    choices = sc.initial_choices()
    # Sem escalar nada no pico da R4, falhas passam de 20% e limitam a rodada a 20.
    sim = SimulationEngine.simulate(sc, r4, choices, choices, {}, 0.0, {})
    assert sim.saturation_error_rate > 0.20
    assert sim.score == 20.0
    assert sim.capped_by is not None
    assert "20%" in sim.capped_by


def test_tradeoff_never_dominates_or_claims_contract_past_game_end():
    loaded = _load("entregai")
    sc = loaded.scenario
    r5 = sc.rounds[4]
    # Jogador entra na última rodada (5/5) com pt_active já desbloqueado e troca para br_only.
    prev = sc.initial_choices()
    prev["app_tier"] = "medium"
    prev["db_shape"] = "replicas"
    prev["async_work"] = "queue_ha"
    prev["edge"] = "basic"
    prev["regions"] = "pt_active"
    prev["backup_failover"] = "auto"

    submitted = dict(prev)
    submitted["regions"] = "br_only"
    sim = SimulationEngine.simulate(sc, r5, submitted, prev, {}, 0.0, {})
    tr = TradeoffAnalyzer.analyze(sc, loaded.gabarito, r5, submitted, prev, {}, 0.0, sim, {})
    if tr.available:
        assert "r6" not in tr.summary.lower()
        assert "alternativa válida" not in tr.headline.lower()
        alt_choices = dict(submitted)
        alt_choices[str(tr.decision_id)] = str(tr.to_option_id)
        assert TradeoffAnalyzer._strictly_better_anywhere(
            sc,
            sim,
            SimulationEngine.simulate(sc, r5, alt_choices, prev, {}, 0.0, {}),
        )


def test_tradeoff_mentions_eliminatory_break_and_all_changed_flows():
    loaded = _load("bilheteria")
    sc = loaded.scenario
    r1 = sc.rounds[0]
    prev = sc.initial_choices()
    submitted = dict(prev)
    submitted["app_tier"] = "medium"
    submitted["db_shape"] = "primary_replica"
    sim = SimulationEngine.simulate(sc, r1, submitted, prev, {}, 0.0, {})
    tr = TradeoffAnalyzer.analyze(sc, loaded.gabarito, r1, submitted, prev, {}, 0.0, sim, {})
    assert tr.available is True
    assert "alternativa válida" not in tr.headline.lower()
    # Se uma alternativa muda vitrine e reserva, ambos precisam aparecer no texto.
    if tr.decision_id == "app_tier":
        assert "vitrine" in tr.summary.lower()
        assert "reserva" in tr.summary.lower()


def test_tradeoff_reports_eliminatory_violation_on_eu_data_round():
    loaded = _load("bilheteria")
    sc = loaded.scenario
    r5 = sc.rounds[4]
    prev = sc.initial_choices()
    prev["app_tier"] = "medium"
    prev["db_shape"] = "primary_replica"
    prev["async_work"] = "queue_fair"
    prev["regions"] = "eu_vault"
    prev["backup_failover"] = "auto_ha"
    prev["billing"] = "on_demand"
    sim = SimulationEngine.simulate(sc, r5, prev, prev, {}, 0.0, {})
    tr = TradeoffAnalyzer.analyze(sc, loaded.gabarito, r5, prev, prev, {}, 0.0, sim, {})
    if tr.available and tr.to_option_id == "br_only":
        assert "eliminatório" in tr.summary.lower()


def test_quote_flags_cost_target_and_zero_at_and_active_tags():
    sc = _load("bilheteria").scenario
    r3 = sc.rounds[2]  # budget 54.000, zero_at 63.000
    cur = sc.initial_choices()
    over_target = dict(cur)
    over_target["app_tier"] = "large"  # 29.000
    over_target["db_shape"] = "sharded"  # 34.000 -> 63.000
    over_target["regions"] = "eu_vault"  # 7.500 -> 70.500 (> 63.000)
    q = SimulationEngine.quote(sc, r3, cur, {}, 0.0, over_target, {})
    assert q.exceeds_cost_target is True
    assert q.exceeds_cost_zero_at is True
    assert q.cost_target_effective == 54000.0
    assert q.cost_zero_at_effective == 63000.0
    assert "data_in_eu" in q.active_tags


def test_stage_availability_note_mismatch_is_rejected():
    sc = _load("entregai").scenario
    data = sc.model_dump()
    for dec in data["decisions"]:
        if dec["id"] == "cache":
            for opt in dec["options"]:
                if opt["id"] == "redundant":
                    opt["stages"][0]["note"] = "Absorve 80%; etapa 99,98%"
    with pytest.raises(ScenarioLoadError, match="99,97%"):
        ScenarioLoader._validate_stage_availability_notes(sc.model_validate(data))


def test_grade_scale_thresholds():
    assert GradeScale.from_score(90.0) == Grade.S
    assert GradeScale.from_score(89.9) == Grade.A
    assert GradeScale.from_score(75.0) == Grade.A
    assert GradeScale.from_score(74.9) == Grade.B
    assert GradeScale.from_score(55.0) == Grade.B
    assert GradeScale.from_score(54.9) == Grade.C

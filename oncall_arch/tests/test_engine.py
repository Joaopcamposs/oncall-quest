"""Testes de contas conferidas à mão, contratos, piso, saldo, eliminatório e RTT por fluxo."""

from pathlib import Path

import pytest

from oncall_arch.backend.domain.scenario import Grade
from oncall_arch.backend.services.engine import (
    GradeScale,
    NumberFormatter,
    SimulationEngine,
    TradeoffAnalyzer,
)
from oncall_arch.backend.services.scenario_loader import ScenarioLoader


def _load(scenario_id: str):
    """Carrega um cenário validado para testar contas reais do motor."""
    return ScenarioLoader.load_all(Path("oncall_arch/scenarios"))[scenario_id]


def test_hand_calculated_round_one_entregai():
    sc = _load("entregai").scenario
    r1 = sc.rounds[0]
    choices = sc.initial_choices()

    # Entregaí R1 (estado inicial: 420 read/s, 130 write/s, só BR RTT 25 ms):
    # - app (small): read 420/650=0.64615 -> 18/0.35385 = 50.9 ms; write 130/160=0.8125 -> 128.0 ms
    #   disp app = 1 - (1 - 0.96)^2 = 0.9984
    # - db (single): read 420/450=0.9333 -> 20/0.0667 = 300.0 ms; write 130/180=0.7222 -> 100.8 ms
    #   disp db = 0.993
    # - failover (manual): disp = 0.99
    # read = 50.9 + 300.0 + 25 = 375.9 ms; write = 128.0 + 100.8 + 25 = 253.8 ms
    # Custo = 4000 + 5500 = 9500
    sim = SimulationEngine.simulate(sc, r1, choices, choices, {}, 0.0, {})
    assert sim.monthly_cost == 9500.0
    assert sim.flows["read"].weighted_latency_ms == pytest.approx(375.9, abs=0.4)
    assert sim.flows["write"].weighted_latency_ms == pytest.approx(253.8, abs=0.4)
    assert sim.infra_availability == pytest.approx(0.9984 * 0.993 * 0.99, abs=1e-4)
    # R1 sem mexer não pode atingir nota A (< 75).
    assert sim.score < 75.0


def test_edge_rtt_reduction_applies_only_to_served_flows():
    sc = _load("bilheteria").scenario
    r3 = sc.rounds[2]
    choices = sc.initial_choices()
    choices["app_tier"] = "medium"
    choices["db_shape"] = "primary_replica"
    choices["edge"] = "smart"  # reduz 110 ms PT APENAS na vitrine (browse), nunca em reserve!
    choices["regions"] = "br_only"

    sim = SimulationEngine.simulate(sc, r3, choices, choices, {}, 0.0, {})
    # Vitrine PT: 195 - 110 = 85 ms. Reserva PT: 195 ms (borda não reduz reserva!).
    assert sim.flows["browse"].region_rtt_ms["pt"] == pytest.approx(85.0, abs=0.1)
    assert sim.flows["reserve"].region_rtt_ms["pt"] == pytest.approx(195.0, abs=0.1)


def test_contract_floor_and_auto_revert_on_expiry():
    sc = _load("entregai").scenario
    r1 = sc.rounds[0]
    cur = sc.initial_choices()
    signed = dict(cur)
    signed["app_tier"] = "medium"
    signed["billing"] = "reserve_2"  # 2 rodadas (trava R1 e R2), piso 100% da assinatura

    sim1 = SimulationEngine.simulate(sc, r1, signed, cur, {}, 0.0, {})
    expected_floor = round((10500 + 5500) * 0.8, 0)  # 12.800
    assert sim1.calculated_cost == expected_floor
    assert sim1.new_locks["billing"] == 2
    assert sim1.new_commitments["billing"] == expected_floor

    # Na R2, tentar reduzir app_tier ainda cobra o piso contratual (12.800).
    shrunk = dict(signed)
    shrunk["app_tier"] = "small"
    r2 = sc.rounds[1]
    q2 = SimulationEngine.quote(sc, r2, signed, sim1.new_locks, 0.0, shrunk, sim1.new_commitments)
    assert q2.calculated_cost == round((4000 + 5500) * 0.8, 0)
    assert q2.committed_floor == expected_floor
    assert q2.monthly_cost == expected_floor

    # Ao abrir R3, contrato venceu: volta sozinho para 'on_demand' com aviso.
    r3_choices, r3_locks, r3_comms, notices = SimulationEngine.advance_round_state(
        sc, 3, shrunk, sim1.new_locks, sim1.new_commitments
    )
    assert r3_choices["billing"] == "on_demand"
    assert "billing" not in r3_locks
    assert "billing" not in r3_comms
    assert len(notices) == 1


def test_cash_carryover_cap_positive_and_full_negative():
    sc = _load("entregai").scenario
    r4 = sc.rounds[3]  # budget 19.000, cap 20% = 3.800
    applied_pos, cap = SimulationEngine.compute_applied_cash(r4, 15000.0)
    assert cap == 3800.0
    assert applied_pos == 3800.0

    applied_neg, _ = SimulationEngine.compute_applied_cash(r4, -4000.0)
    assert applied_neg == -4000.0


def test_eliminatory_requirement_caps_round_score():
    sc = _load("bilheteria").scenario
    r2 = sc.rounds[1]
    choices = sc.initial_choices()
    choices["app_tier"] = "medium"
    choices["db_shape"] = "sharded"
    choices["cache"] = "aggressive"  # viola consistência forte (eliminatório: teto 50)
    choices["async_work"] = "queue_issue"
    choices["billing"] = "reserve_3"

    sim = SimulationEngine.simulate(sc, r2, choices, choices, {}, 0.0, {})
    assert sim.raw_score > 50.0
    assert sim.score == 50.0
    assert sim.capped_by == "Consistência forte de assentos"


def test_removing_component_costs_effort():
    sc = _load("entregai").scenario
    r2 = sc.rounds[1]
    cur = sc.initial_choices()
    cur["cache"] = "short"
    removed = dict(cur)
    removed["cache"] = "none"
    q = SimulationEngine.quote(sc, r2, cur, {}, 0.0, removed, {})
    assert q.effort_used == 1
    assert q.effort_breakdown[0].to_option_id == "none"


def test_availability_formatter_never_rounds_below_one_to_100():
    assert NumberFormatter.availability(0.999999) == "99,99%"
    assert NumberFormatter.availability(0.99995) == "99,99%"
    assert NumberFormatter.availability(1.0) == "100,00%"


def test_tradeoff_never_suggests_locked_or_over_effort_neighbor():
    loaded = _load("entregai")
    sc = loaded.scenario
    r4 = sc.rounds[3]
    cur = sc.initial_choices()
    cur["regions"] = "pt_active"
    locks = {"regions": 4}
    sim = SimulationEngine.simulate(sc, r4, cur, cur, locks, 0.0, {})
    tradeoff = TradeoffAnalyzer.analyze(sc, loaded.gabarito, r4, cur, cur, locks, 0.0, sim, {})
    if tradeoff.available:
        assert tradeoff.decision_id != "regions"
        assert tradeoff.effort_used is not None
        assert tradeoff.effort_used <= r4.effort_limit


def test_grade_scale_thresholds():
    assert GradeScale.from_score(90.0) == Grade.S
    assert GradeScale.from_score(89.9) == Grade.A
    assert GradeScale.from_score(75.0) == Grade.A
    assert GradeScale.from_score(74.9) == Grade.B
    assert GradeScale.from_score(55.0) == Grade.B
    assert GradeScale.from_score(54.9) == Grade.C

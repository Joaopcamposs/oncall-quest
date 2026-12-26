"""Testes de contas conferidas à mão, saturação, contratos, esforço e saldo acumulado."""

from pathlib import Path

import pytest

from oncall_arch.backend.domain.scenario import Grade
from oncall_arch.backend.services.engine import GradeScale, SimulationEngine, TradeoffAnalyzer
from oncall_arch.backend.services.scenario_loader import ScenarioLoader


def _load_entregai():
    """Carrega o cenário Entregaí para testar contas reais do motor."""
    loaded = ScenarioLoader.load_all(Path("oncall_arch/scenarios"))
    return loaded["entregai"]


def test_hand_calculated_round_one_entregai():
    loaded = _load_entregai()
    sc = loaded.scenario
    r1 = sc.rounds[0]
    choices = sc.initial_choices()

    # Conta manual para Entregaí R1 (estado inicial: 280 read/s, 90 write/s, só BR RTT 25 ms):
    # - edge: passthrough (0 ms, disp 1)
    # - app (small): read 800 (u=0.35 -> 16/0.65 = 24.6 ms), write 200 (u=0.45 -> 40.0 ms)
    #   disp app = 1 - (1 - 0.96)^2 = 0.9984
    # - cache: passthrough
    # - queue: passthrough
    # - db (single): read 500 (u=0.56 -> 18/0.44 = 40.9 ms), write 220 (u=90/220 -> 44.0 ms)
    #   disp db = 0.994
    # - failover (manual): disp = 0.992
    # Total read latency = 24.615 + 40.909 + 25 = 90.5 ms
    # Total write latency = 40.0 + 44.0 + 25 = 109.0 ms
    # Infra availability = 0.9984 * 0.994 * 0.992 = 0.98447
    # Custo = 4000 + 5000 = 9000; orçamento = 22000; saldo após = +13000
    sim = SimulationEngine.simulate(sc, r1, choices, choices, {}, 0.0)
    assert sim.monthly_cost == 9000.0
    assert sim.cash_delta == 13000.0
    assert sim.cash_balance_after == 13000.0
    assert sim.flows["read"].weighted_latency_ms == pytest.approx(90.5, abs=0.2)
    assert sim.flows["write"].weighted_latency_ms == pytest.approx(109.0, abs=0.2)
    assert sim.saturation_error_rate == 0.0
    assert sim.infra_availability == pytest.approx(0.9984 * 0.994 * 0.992, abs=1e-4)
    assert sim.effective_availability == pytest.approx(sim.infra_availability, abs=1e-6)


def test_saturation_drops_excess_and_caps_latency():
    loaded = _load_entregai()
    sc = loaded.scenario
    r2 = sc.rounds[1]  # 2400 read/s, 320 write/s
    choices = sc.initial_choices()

    # No estado inicial em R2:
    # - read: app cap 800 -> drop 1600, sobram 800; db cap 500 -> drop 300 (total read = 1900).
    # - write: app cap 200 -> drop 120, sobram 200; db cap 220 -> drop 0 (total write = 120).
    # - total drop = 2020 / 2720 = 0.742647
    sim = SimulationEngine.simulate(sc, r2, choices, choices, {}, 0.0)
    assert sim.flows["read"].dropped_rps == pytest.approx(1900.0, abs=0.1)
    assert sim.flows["write"].dropped_rps == pytest.approx(120.0, abs=0.1)
    assert sim.saturation_error_rate == pytest.approx(2020 / 2720, abs=1e-3)
    assert sim.bottleneck is not None
    assert sim.bottleneck.saturated is True
    assert sim.flows["read"].stages[1].stage_latency_ms == 5000.0


def test_cache_absorption_reduces_downstream_db_load():
    loaded = _load_entregai()
    sc = loaded.scenario
    r2 = sc.rounds[1]
    base_choices = sc.initial_choices()
    with_cache = dict(base_choices)
    with_cache["app_tier"] = "medium"
    with_cache["cache"] = "redundant"  # absorve 80% das leituras

    sim = SimulationEngine.simulate(sc, r2, with_cache, base_choices, {}, 0.0)
    # 2400 leituras -> app(2600) OK -> cache(11000) absorve 80% -> db recebe 480 (<= 500)!
    db_stage = next(s for s in sim.flows["read"].stages if s.component_id == "db")
    assert db_stage.load_in_rps == pytest.approx(480.0, abs=0.1)
    assert db_stage.dropped_rps == 0.0
    assert db_stage.saturated is False


def test_discount_multiplier_only_applies_to_discountable_items():
    loaded = _load_entregai()
    sc = loaded.scenario
    choices = sc.initial_choices()
    choices["billing"] = "reserve_2"  # -20%
    base_cost, discount, monthly, mult = SimulationEngine.compute_cost(sc, choices)
    assert base_cost == 9000.0
    assert mult == 0.8
    assert monthly == 7200.0
    assert discount == 1800.0


def test_past_decisions_effort_data_level_and_contract_lock():
    loaded = _load_entregai()
    sc = loaded.scenario
    # Na R4 (data_level=2), migrar db single -> sharded custa base 4 + 1*2 = 6 (passa do limite 5!).
    r4 = sc.rounds[3]
    cur = sc.initial_choices()
    proposed = dict(cur)
    proposed["db_shape"] = "sharded"
    q = SimulationEngine.quote(sc, r4, cur, {}, 0.0, proposed)
    assert q.effort_used == 6
    assert q.is_valid is False
    assert any("Esforço total" in v for v in q.violations)

    # Contrato: adotar pt_active na R3 trava por 2 rodadas (até fim da R4).
    r3_choices = dict(cur)
    r3_choices["regions"] = "pt_active"
    locks_after_r3 = SimulationEngine.compute_locks_after_round(sc, 3, cur, {}, r3_choices)
    assert locks_after_r3["regions"] == 4

    # Na R4, tentar sair de pt_active é bloqueado pelo contrato.
    r4_exit = dict(r3_choices)
    r4_exit["regions"] = "br_only"
    q_locked = SimulationEngine.quote(sc, r4, r3_choices, locks_after_r3, 0.0, r4_exit)
    assert q_locked.is_valid is False
    assert any("Contrato ativo" in v for v in q_locked.violations)

    # Na R5, contrato expirou: troca permitida.
    r5 = sc.rounds[4]
    q_free = SimulationEngine.quote(sc, r5, r3_choices, locks_after_r3, 0.0, r4_exit)
    assert q_free.is_valid is True


def test_tradeoff_never_suggests_locked_or_over_effort_neighbor():
    loaded = _load_entregai()
    sc = loaded.scenario
    r4 = sc.rounds[3]
    cur = sc.initial_choices()
    cur["regions"] = "pt_active"
    locks = {"regions": 4}
    sim = SimulationEngine.simulate(sc, r4, cur, cur, locks, 0.0)
    tradeoff = TradeoffAnalyzer.analyze(sc, loaded.gabarito, r4, cur, cur, locks, 0.0, sim)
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

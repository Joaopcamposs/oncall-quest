"""Garantias automáticas de balanceamento (S 94-98, dois S distintos, mecânicas, R1/R2/R5)."""

from itertools import product
from pathlib import Path

from oncall_arch.backend.services.balancer import BalanceSolver
from oncall_arch.backend.services.engine import SimulationEngine
from oncall_arch.backend.services.scenario_loader import ScenarioLoader


def test_all_scenarios_satisfy_strict_balance_guarantees():
    loaded = ScenarioLoader.load_all(Path("oncall_arch/scenarios"))
    assert len(loaded) >= 2

    for scenario_id, item in loaded.items():
        report = BalanceSolver.analyze(item.scenario, item.gabarito)
        assert 94.0 <= report.best_score <= 98.0, (
            f"{scenario_id}: melhor caminho deu {report.best_score}, esperado entre 94 e 98."
        )
        assert report.distinct_s_pair is not None, (
            f"{scenario_id}: precisa de >= 2 caminhos S (>= 90) diferindo em >= 2 "
            "decisões estruturais."
        )
        assert report.distinct_a_pair is not None, (
            f"{scenario_id}: precisa de >= 2 caminhos A+ diferindo em >= 2 decisões estruturais."
        )
        for policy_name, score in report.policy_scores.items():
            if policy_name == "greedy_immediate":
                continue
            assert score < 75.0, (
                f"{scenario_id}: política mecânica '{policy_name}' deu {score}, esperado < 75."
            )
        assert report.random_median_500 < 75.0, (
            f"{scenario_id}: mediana de 500 partidas aleatórias deu {report.random_median_500}."
        )
        assert report.greedy_gap_below_best >= 8.0, (
            f"{scenario_id}: gulosa imediata ficou só {report.greedy_gap_below_best} pts abaixo "
            f"do melhor ({report.best_score} vs {report.policy_scores['greedy_immediate']})."
        )
        assert report.round_one_do_nothing_score < 75.0, (
            f"{scenario_id}: não mudar nada na R1 deu {report.round_one_do_nothing_score}."
        )
        assert report.useless_options == [], (
            f"{scenario_id}: opções inúteis: {report.useless_options}"
        )
        assert report.always_mandatory_options == [], (
            f"{scenario_id}: opções obrigatórias sem justificativa: "
            f"{report.always_mandatory_options}"
        )
        assert report.trap_found is not None, (
            f"{scenario_id}: precisa de decisão boa cedo que cobra preço depois."
        )
        if scenario_id == "bilheteria":
            assert report.r2_from_r1_initial_best >= 75.0, (
                f"bilheteria: R2 saindo do estado inicial deu {report.r2_from_r1_initial_best}, "
                "esperado >= 75."
            )
            sc = item.scenario
            r5 = sc.rounds[4]
            all_states = list(product(*[range(len(d.options)) for d in sc.decisions]))
            r4_reasonable = [
                {
                    "app_tier": "medium",
                    "db_shape": "primary_replica",
                    "cache": "none",
                    "async_work": "queue_fair",
                    "edge": "basic",
                    "regions": "eu_vault",
                    "backup_failover": "auto_ha",
                    "billing": "on_demand",
                },
                {
                    "app_tier": "large",
                    "db_shape": "primary_replica",
                    "cache": "none",
                    "async_work": "queue_fair",
                    "edge": "basic",
                    "regions": "eu_vault",
                    "backup_failover": "auto_ha",
                    "billing": "on_demand",
                },
            ]
            for r4_choices in r4_reasonable:
                found_positive_cost = False
                for st in all_states:
                    cand = {
                        dec.id: dec.options[idx].id
                        for dec, idx in zip(sc.decisions, st, strict=True)
                    }
                    q = SimulationEngine.quote(sc, r5, r4_choices, {}, 0.0, cand, {})
                    if not q.is_valid:
                        continue
                    sim = SimulationEngine.simulate(sc, r5, cand, r4_choices, {}, 0.0, {})
                    if any(r.eliminatory_triggered for r in sim.requirements):
                        continue
                    if sim.capped_by is not None:
                        continue
                    cost_pts = next(r.earned_points for r in sim.requirements if r.id == "r5_cost")
                    if cost_pts > 0.0:
                        found_positive_cost = True
                        break
                assert found_positive_cost, (
                    "bilheteria: R5 não pontua em custo cumprindo eliminatórias "
                    f"a partir de {r4_choices}."
                )

"""Garantias automáticas de balanceamento (políticas mecânicas, gulosa, aleatória e R1/R2)."""

from pathlib import Path

from oncall_arch.backend.services.balancer import BalanceSolver
from oncall_arch.backend.services.scenario_loader import ScenarioLoader


def test_all_scenarios_satisfy_strict_balance_guarantees():
    loaded = ScenarioLoader.load_all(Path("oncall_arch/scenarios"))
    assert len(loaded) >= 2

    for scenario_id, item in loaded.items():
        report = BalanceSolver.analyze(item.scenario, item.gabarito)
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

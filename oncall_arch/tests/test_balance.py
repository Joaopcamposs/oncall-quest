"""Garantias automáticas de balanceamento da seção 'Nota' do DESIGN para todos os cenários."""

from pathlib import Path

from oncall_arch.backend.services.balancer import BalanceSolver
from oncall_arch.backend.services.scenario_loader import ScenarioLoader


def test_all_scenarios_satisfy_balance_guarantees():
    loaded = ScenarioLoader.load_all(Path("oncall_arch/scenarios"))
    assert len(loaded) >= 2

    for scenario_id, item in loaded.items():
        report = BalanceSolver.analyze(item.scenario, item.gabarito)
        assert report.distinct_a_pair is not None, (
            f"{scenario_id}: precisa de >= 2 caminhos A+ diferindo em >= 2 decisões estruturais."
        )
        assert report.do_nothing_score < 75.0, (
            f"{scenario_id}: não mudar nada deu {report.do_nothing_score}, esperado B ou menos."
        )
        assert report.all_first_score < 75.0, (
            f"{scenario_id}: repetir primeira opção deu {report.all_first_score}, esperado <= B."
        )
        assert report.buy_max_score < 75.0, (
            f"{scenario_id}: comprar o máximo deu {report.buy_max_score}, esperado B ou menos."
        )
        assert report.useless_options == [], (
            f"{scenario_id}: opções inúteis (fora de qualquer caminho A+): {report.useless_options}"
        )
        assert report.always_mandatory_options == [], (
            f"{scenario_id}: opções obrigatórias sem justificativa: "
            f"{report.always_mandatory_options}"
        )
        assert report.trap_found is not None, (
            f"{scenario_id}: precisa de ao menos uma decisão boa na rodada que cobra preço depois."
        )

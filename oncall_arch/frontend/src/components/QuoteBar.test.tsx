// Testes da barra de orçamento em tempo real (custo, piso proposto, saldo, ensaio e bloqueio).
import { render, screen } from "@testing-library/react";
import { QuoteBar } from "../components/QuoteBar";
import { strings } from "../strings";
import type { QuoteResponse } from "../types";

const invalidQuote: QuoteResponse = {
  base_cost: 20000,
  discount_amount: 4000,
  calculated_cost: 16000,
  committed_floor: 0,
  proposed_contract_floor: 16000,
  proposed_contract_end_round: 3,
  proposed_contract_label: "Reservado (−20%)",
  discountable_cap: null,
  monthly_cost: 16000,
  cost_multiplier: 0.8,
  budget_monthly: 18000,
  cash_balance: 5000,
  applied_cash: 3600,
  cash_cap_amount: 3600,
  effective_budget: 21600,
  effort_used: 7,
  effort_limit: 5,
  effort_breakdown: [
    {
      decision_id: "db_shape",
      decision_title: "Forma do banco",
      from_option_id: "single",
      from_option_label: "Banco único",
      to_option_id: "sharded",
      to_option_label: "Particionado",
      base_effort: 5,
      data_extra: 2,
      total_effort: 7,
    },
  ],
  stage_loads: [],
  violations: ["Esforço total (7) passa do limite da rodada (5)."],
  is_valid: false,
  active_tags: [],
  cost_target_effective: 21600,
  cost_zero_at_effective: 26600,
  exceeds_cost_target: false,
  exceeds_cost_zero_at: false,
  missing_to_estimate: ["Tempo de resposta por fluxo e região."],
};

test("desabilita Colocar no ar e Ensaiar com violação e exibe piso proposto", () => {
  render(
    <QuoteBar
      quote={invalidQuote}
      currency="R$"
      hasChanges={true}
      submitting={false}
      rehearsing={false}
      rehearsalUsed={false}
      onReset={() => {}}
      onRehearse={() => {}}
      onSubmit={() => {}}
    />,
  );
  expect(screen.getByText("Esforço total (7) passa do limite da rodada (5).")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: strings.deployButton })).toBeDisabled();
  expect(screen.getAllByRole("button", { name: strings.rehearseButton })[0]).toBeDisabled();
  expect(screen.getByText(/Você pagará no mínimo R\$ 16\.000 por mês até o fim da rodada 3\./)).toBeInTheDocument();
  expect(screen.getByText(/R\$ 18\.000 \+ R\$ 3\.600 = R\$ 21\.600/)).toBeInTheDocument();
});

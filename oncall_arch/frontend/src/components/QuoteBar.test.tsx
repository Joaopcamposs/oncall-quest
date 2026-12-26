// Testes da barra de orçamento em tempo real (sem desempenho) e do bloqueio de submissão.
import { render, screen } from "@testing-library/react";
import { QuoteBar } from "../components/QuoteBar";
import { strings } from "../strings";
import type { QuoteResponse } from "../types";

const invalidQuote: QuoteResponse = {
  base_cost: 20000,
  discount_amount: 0,
  monthly_cost: 20000,
  cost_multiplier: 1,
  budget_monthly: 18000,
  cash_balance: 2000,
  effective_budget: 20000,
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
  violations: ["Esforço total (7) passa do limite da rodada (5)."],
  is_valid: false,
  missing_to_estimate: ["Tempo de resposta por fluxo e região."],
};

test("desabilita Colocar no ar quando há violação de esforço e exibe o aviso", () => {
  render(
    <QuoteBar
      quote={invalidQuote}
      currency="R$"
      hasChanges={true}
      submitting={false}
      onReset={() => {}}
      onSubmit={() => {}}
    />,
  );
  expect(screen.getByText("Esforço total (7) passa do limite da rodada (5).")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: strings.deployButton })).toBeDisabled();
  expect(screen.getByText("7 / 5")).toBeInTheDocument();
});

// Testes da página "Como o modelo calcula" com exemplo independente.
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { strings } from "../strings";
import { GuidePage } from "./GuidePage";

test("mostra as fórmulas e o exemplo resolvido Rádio Bairro", () => {
  render(
    <MemoryRouter>
      <GuidePage />
    </MemoryRouter>,
  );
  expect(screen.getByRole("heading", { name: strings.guideTitle })).toBeVisible();
  expect(screen.getByRole("heading", { name: /Rádio Bairro/ })).toBeVisible();
  expect(screen.getByText("86,2 ms")).toBeVisible();
  expect(screen.getByText("99,56%")).toBeVisible();
  expect(screen.getByText("R$ 14.000/mês")).toBeVisible();
});

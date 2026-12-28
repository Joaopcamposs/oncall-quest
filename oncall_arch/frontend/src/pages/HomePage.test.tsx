// Testes da tela inicial do OnCall Arch.
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { vi } from "vitest";
import { strings } from "../strings";
import { HomePage } from "./HomePage";

vi.mock("../api/client", () => ({
  fetchScenarios: vi.fn().mockResolvedValue([
    {
      id: "entregai",
      title: "Entregaí",
      subtitle: "Rastreamento de pedidos",
      difficulty: "medium",
      difficulty_label: "Médio",
      duration: "15 a 20 min",
      summary: "Muita leitura e pouca escrita.",
      round_count: 5,
      decision_count: 8,
    },
  ]),
  createSession: vi.fn(),
}));

test("mostra o título, link para a home, link do guia e cenários carregados", async () => {
  render(
    <MemoryRouter>
      <HomePage />
    </MemoryRouter>,
  );
  expect(screen.getByRole("heading", { name: strings.title })).toBeVisible();
  expect(screen.getByRole("link", { name: new RegExp(strings.allGames) })).toHaveAttribute(
    "href",
    "/",
  );
  expect(screen.getByRole("link", { name: strings.howItCalculates })).toBeVisible();
  expect(await screen.findByRole("heading", { name: "Entregaí" })).toBeVisible();
  expect(screen.getByText("Médio")).toBeVisible();
  expect(screen.getByRole("button", { name: strings.startScenario })).toBeEnabled();
});

test("mostra aviso de retenção antes da lista e sem caixa de aceite", async () => {
  render(
    <MemoryRouter>
      <HomePage />
    </MemoryRouter>,
  );
  const notice = screen.getByText(
    "Suas escolhas ficam gravadas para melhorar o jogo. Elas são apagadas 90 dias depois do início, ou antes, se você apagar.",
  );
  expect(notice).toBeVisible();
  expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();

  const scenarioHeading = await screen.findByRole("heading", { name: "Entregaí" });
  expect(notice.compareDocumentPosition(scenarioHeading) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
});

test("mostra status de partida apagada quando vem de remoção", async () => {
  render(
    <MemoryRouter initialEntries={[{ pathname: "/", state: { sessionDeleted: true } }]}>
      <HomePage />
    </MemoryRouter>,
  );
  expect(screen.getByRole("status")).toHaveTextContent(strings.deleteSessionSuccess);
  expect(await screen.findByRole("heading", { name: "Entregaí" })).toBeVisible();
});

// Testes de remoção de partida pela PlayPage real integrada com a rota inicial.
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, expect, test, vi } from "vitest";
import { ApiError, deleteSession, fetchQuote, fetchScenarios, fetchSession } from "../api/client";
import { LAST_SESSION_KEY } from "../lib/format";
import { strings } from "../strings";
import type { SessionState } from "../types";
import { HomePage } from "./HomePage";
import { PlayPage } from "./PlayPage";

vi.mock("../api/client", async () => {
  const actual = await vi.importActual<typeof import("../api/client")>("../api/client");
  return {
    ...actual,
    deleteSession: vi.fn(),
    fetchQuote: vi.fn(),
    fetchScenarios: vi.fn(),
    fetchSession: vi.fn(),
    rehearseRound: vi.fn(),
    submitRound: vi.fn(),
  };
});

function minimalSession(sessionId: string): SessionState {
  return {
    session_id: sessionId,
    scenario_id: "entregai",
    scenario_title: "Entregaí",
    scenario_subtitle: "Rastreamento de pedidos",
    difficulty: "medium",
    difficulty_label: "Médio",
    situation: "Situação inicial.",
    currency: "R$",
    total_rounds: 1,
    current_round_number: 1,
    finished: true,
    cash_balance: 0,
    current_monthly_cost: 1000,
    current_choices: {},
    current_locks: {},
    current_commitments: {},
    committed_floor: 0,
    discountable_cap: null,
    expired_notices: [],
    current_rehearsal: null,
    tags_legend: {},
    glossary: [],
    flows: [],
    regions: [],
    components: [],
    decisions: [],
    current_round: null,
    history: [],
    final_summary: {
      final_score: 90,
      grade: "S",
      total_rounds: 1,
      final_cash_balance: 0,
      trap_note: "Nota.",
      example_paths: [],
    },
  };
}

function renderPlayWithHome(sessionId: string) {
  return render(
    <MemoryRouter initialEntries={[`/play/${sessionId}`]}>
      <Routes>
        <Route path="/" element={<HomePage />} />
        <Route path="/play/:sessionId" element={<PlayPage />} />
      </Routes>
    </MemoryRouter>,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  localStorage.clear();
  vi.mocked(fetchScenarios).mockResolvedValue([]);
  vi.mocked(fetchQuote).mockResolvedValue({} as never);
});

test("204 na PlayPage limpa LAST_SESSION_KEY e volta à home com Partida apagada.", async () => {
  localStorage.setItem(LAST_SESSION_KEY, "sid-1");
  vi.mocked(fetchSession).mockResolvedValue(minimalSession("sid-1"));
  vi.mocked(deleteSession).mockResolvedValue(undefined);

  renderPlayWithHome("sid-1");

  const trigger = await screen.findByRole("button", { name: strings.deleteSessionButton });
  fireEvent.click(trigger);
  fireEvent.click(screen.getByRole("button", { name: strings.deleteSessionConfirmAction }));

  expect(await screen.findByRole("status")).toHaveTextContent(strings.deleteSessionSuccess);
  expect(localStorage.getItem(LAST_SESSION_KEY)).toBeNull();
  expect(deleteSession).toHaveBeenCalledWith("sid-1");
});

test("404 na PlayPage limpa LAST_SESSION_KEY e volta à home com Partida apagada.", async () => {
  localStorage.setItem(LAST_SESSION_KEY, "sid-2");
  vi.mocked(fetchSession).mockResolvedValue(minimalSession("sid-2"));
  vi.mocked(deleteSession).mockRejectedValue(new ApiError(404, "Partida não encontrada."));

  renderPlayWithHome("sid-2");

  const trigger = await screen.findByRole("button", { name: strings.deleteSessionButton });
  fireEvent.click(trigger);
  fireEvent.click(screen.getByRole("button", { name: strings.deleteSessionConfirmAction }));

  expect(await screen.findByRole("status")).toHaveTextContent(strings.deleteSessionSuccess);
  expect(localStorage.getItem(LAST_SESSION_KEY)).toBeNull();
  expect(deleteSession).toHaveBeenCalledWith("sid-2");
});

test("500 na PlayPage mantém a tela, preserva LAST_SESSION_KEY e mostra o erro", async () => {
  localStorage.setItem(LAST_SESSION_KEY, "sid-3");
  vi.mocked(fetchSession).mockResolvedValue(minimalSession("sid-3"));
  vi.mocked(deleteSession).mockRejectedValue(new ApiError(500, "Erro interno. Tente de novo."));

  renderPlayWithHome("sid-3");

  const trigger = await screen.findByRole("button", { name: strings.deleteSessionButton });
  fireEvent.click(trigger);
  fireEvent.click(screen.getByRole("button", { name: strings.deleteSessionConfirmAction }));

  const alert = await screen.findByRole("alert");
  expect(alert).toHaveTextContent("Erro interno. Tente de novo.");
  expect(screen.queryByRole("status")).not.toBeInTheDocument();
  expect(localStorage.getItem(LAST_SESSION_KEY)).toBe("sid-3");
});

test("apagar outra partida preserva LAST_SESSION_KEY existente", async () => {
  localStorage.setItem(LAST_SESSION_KEY, "outra-partida");
  vi.mocked(fetchSession).mockResolvedValue(minimalSession("sid-4"));
  vi.mocked(deleteSession).mockResolvedValue(undefined);

  renderPlayWithHome("sid-4");

  const trigger = await screen.findByRole("button", { name: strings.deleteSessionButton });
  fireEvent.click(trigger);
  fireEvent.click(screen.getByRole("button", { name: strings.deleteSessionConfirmAction }));

  expect(await screen.findByRole("status")).toHaveTextContent(strings.deleteSessionSuccess);
  await waitFor(() => expect(deleteSession).toHaveBeenCalledWith("sid-4"));
  expect(localStorage.getItem(LAST_SESSION_KEY)).toBe("outra-partida");
});

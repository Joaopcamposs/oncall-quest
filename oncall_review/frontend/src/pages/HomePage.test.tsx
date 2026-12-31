// Testes da tela inicial: lista PRs sem vazar quantidade de problemas e link para a home do site.
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { vi } from "vitest";
import { HomePage } from "./HomePage";
import { strings } from "../strings";

beforeEach(() => {
  localStorage.clear();
  vi.restoreAllMocks();
});

test("mostra título, PRs retornados pela API e link para todos os jogos", async () => {
  vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
    new Response(
      JSON.stringify([
        {
          id: "customer-order-history",
          title: "feat: histórico de pedidos",
          summary: "Listagem paginada.",
          difficulty: "easy",
          estimated_minutes: 10,
          additions: 120,
          deletions: 10,
          changed_files: 4,
          total_files: 5,
          pr_number: 418,
          author: "camila.santos",
        },
      ]),
      { status: 200, headers: { "Content-Type": "application/json" } },
    ),
  );

  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <HomePage />
      </MemoryRouter>
    </QueryClientProvider>,
  );

  expect(screen.getByRole("heading", { name: strings.title })).toBeVisible();
  expect(await screen.findByText("feat: histórico de pedidos")).toBeVisible();
  expect(screen.getByRole("link", { name: new RegExp(strings.allGames) })).toHaveAttribute("href", "/");
});

test("mostra aviso de retomada quando há partida salva no navegador", async () => {
  localStorage.setItem(
    "oncall-review:active-session",
    JSON.stringify({ sessionId: "abc123", scenarioTitle: "PR salvo" }),
  );
  vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
    new Response(JSON.stringify([]), { status: 200, headers: { "Content-Type": "application/json" } }),
  );

  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <HomePage />
      </MemoryRouter>
    </QueryClientProvider>,
  );

  expect(await screen.findByText("PR salvo")).toBeVisible();
  expect(screen.getByRole("link", { name: strings.resumeBannerCta })).toHaveAttribute(
    "href",
    "/sessions/abc123",
  );
});

test("exibe a nota da primeira revisão gravada por PR e separa arquivos de referência", async () => {
  localStorage.setItem(
    "oncall-review:first-results",
    JSON.stringify({
      "customer-order-history": {
        score: 62,
        grade: "B",
        submittedAt: "2026-12-25T10:00:00Z",
      },
    }),
  );
  vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
    new Response(
      JSON.stringify([
        {
          id: "customer-order-history",
          title: "feat: histórico de pedidos",
          summary: "Listagem paginada.",
          difficulty: "easy",
          estimated_minutes: 10,
          additions: 120,
          deletions: 10,
          changed_files: 4,
          total_files: 6,
          pr_number: 418,
          author: "camila.santos",
        },
      ]),
      { status: 200, headers: { "Content-Type": "application/json" } },
    ),
  );

  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <HomePage />
      </MemoryRouter>
    </QueryClientProvider>,
  );

  expect(await screen.findByText("Primeira revisão: 62, B")).toBeVisible();
  expect(screen.getByText(/4 alterados · 2 ref\./i)).toBeVisible();
});

test("mostra aviso de gravação antes da lista e sem caixa de aceite", async () => {
  vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
    new Response(
      JSON.stringify([
        {
          id: "customer-order-history",
          title: "feat: histórico de pedidos",
          summary: "Listagem paginada.",
          difficulty: "easy",
          estimated_minutes: 10,
          additions: 120,
          deletions: 10,
          changed_files: 4,
          total_files: 5,
          pr_number: 418,
          author: "camila.santos",
        },
      ]),
      { status: 200, headers: { "Content-Type": "application/json" } },
    ),
  );

  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <HomePage />
      </MemoryRouter>
    </QueryClientProvider>,
  );

  const notice = screen.getByText(
    "Sua revisão fica gravada para melhorar o jogo. Ela é apagada 90 dias depois do início, ou antes, se você apagar. Não escreva dados da sua empresa nem de outras pessoas.",
  );
  const prTitle = await screen.findByText("feat: histórico de pedidos");
  expect(notice).toBeVisible();
  expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
  expect(notice.compareDocumentPosition(prTitle) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
});

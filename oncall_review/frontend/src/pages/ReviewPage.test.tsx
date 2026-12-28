// Testes do fluxo completo de revisão: marcação, persistência de rascunho, Esc e envio.
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createMemoryRouter, RouterProvider } from "react-router-dom";
import { vi } from "vitest";
import { HomePage } from "./HomePage";
import { ReviewPage } from "./ReviewPage";
import { strings } from "../strings";
import type { CategoriesPayload, ReviewResult, SessionDetail } from "../types";

const MOCK_CATEGORIES: CategoriesPayload = {
  categories: [
    {
      id: "query_performance",
      label: "Consulta ineficiente",
      description: "Consulta dentro de laço (N+1) ou busca repetida no banco.",
    },
    {
      id: "auth_and_leak",
      label: "Autorização e vazamento de dados",
      description: "Acesso a dado de outro usuário ou campo interno exposto.",
    },
  ],
  scoring_rules: {
    total_issue_points: 100,
    wrong_category_factor: 0.5,
    false_positive_penalty: 10,
    duplicate_wrong_after_hit_penalty: 10,
    approve_with_severe_penalty: 20,
    min_score: 0,
    max_comments: 20,
    line_tolerance: 3,
    grades: [
      { grade: "S", min_score: 90 },
      { grade: "A", min_score: 75 },
      { grade: "B", min_score: 55 },
      { grade: "C", min_score: 0 },
    ],
  },
};

const MOCK_SESSION: SessionDetail = {
  session_id: "sid-1",
  scenario_id: "customer-order-history",
  title: "feat: histórico de pedidos",
  summary: "Resumo.",
  difficulty: "easy",
  estimated_minutes: 10,
  pr: {
    number: 418,
    author: "camila.santos",
    source_branch: "feat/orders",
    target_branch: "main",
    commits: 2,
  },
  description: "Descrição do PR.",
  context: "Contexto do sistema.",
  additions: 2,
  deletions: 0,
  created_at: "2026-12-25T00:00:00Z",
  submitted_at: null,
  result: null,
  files: [
    {
      path: "router.py",
      language: "text",
      status: "modified",
      additions: 2,
      deletions: 0,
      head_content: "for order in page:\n    items = fetch_items(order.id)",
      hunks: [
        {
          old_start: 1,
          old_count: 0,
          new_start: 1,
          new_count: 2,
          lines: [
            { kind: "added", old_line: null, new_line: 1, content: "for order in page:" },
            { kind: "added", old_line: null, new_line: 2, content: "    items = fetch_items(order.id)" },
          ],
        },
      ],
    },
  ],
};

const MOCK_RESULT: ReviewResult = {
  verdict: "request_changes",
  score: 100,
  grade: "S",
  breakdown: {
    issues_earned: 100,
    false_positive_penalties: 0,
    duplicate_penalties: 0,
    verdict_penalty: 0,
    raw_score: 100,
    final_score: 100,
    approved_with_severe: false,
  },
  issues: [
    {
      id: "n-plus-one",
      title: "Consulta N+1",
      severity: "medium",
      weight: 100,
      earned_points: 100,
      status: "hit",
      accepted_categories: ["query_performance"],
      chosen_category: "query_performance",
      primary_line: { file: "router.py", side: "new", line: 2 },
      matched_line: { file: "router.py", side: "new", line: 2 },
      accepted_lines: [{ file: "router.py", side: "new", line: 2 }],
      explanation: "Busca dentro do laço.",
      production_impact: "Sobrecarga no banco.",
      fix: "Usar IN em lote.",
    },
  ],
  comments: [
    {
      file: "router.py",
      side: "new",
      line: 2,
      category: "query_performance",
      note: "N+1 claro.",
      line_content: "    items = fetch_items(order.id)",
      outcome: "hit",
      points_delta: 100,
      issue_id: "n-plus-one",
      issue_title: "Consulta N+1",
      accepted_categories: ["query_performance"],
      explanation: "Busca dentro do laço.",
    },
  ],
};

function renderPage(initialSession: SessionDetail = MOCK_SESSION) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const router = createMemoryRouter(
    [
      { path: "/", element: <HomePage /> },
      { path: "/sessions/:sessionId", element: <ReviewPage /> },
    ],
    {
      initialEntries: [`/sessions/${initialSession.session_id}`],
    },
  );
  return {
    client,
    ...render(
      <QueryClientProvider client={client}>
        <RouterProvider router={router} />
      </QueryClientProvider>,
    ),
  };
}

beforeEach(() => {
  localStorage.clear();
  vi.restoreAllMocks();
});

test("marca linha, fecha com Esc, salva rascunho e envia revisão exibindo nota", async () => {
  const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    if (url.endsWith("/review") && init?.method === "POST") {
      return new Response(JSON.stringify(MOCK_RESULT), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }
    if (url.includes("/categories")) {
      return new Response(JSON.stringify(MOCK_CATEGORIES), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }
    return new Response(JSON.stringify(MOCK_SESSION), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    });
  });

  const user = userEvent.setup();
  renderPage();

  const lineBtn = await screen.findByRole("button", { name: /router\.py, linha 2/i });
  await user.click(lineBtn);

  // Dialog abre e fecha com Esc.
  expect(screen.getByRole("dialog")).toBeVisible();
  await user.keyboard("{Escape}");
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();

  // Reabre, escolhe categoria e anotação e salva.
  await user.click(lineBtn);
  const dialog = screen.getByRole("dialog");
  await user.selectOptions(within(dialog).getByLabelText(strings.commentDialog.categoryLabel), "query_performance");
  await user.type(within(dialog).getByLabelText(strings.commentDialog.noteLabel), "N+1 claro.");
  await user.click(within(dialog).getByRole("button", { name: strings.commentDialog.save }));

  // Rascunho persistido com prefixo oncall-review:.
  const saved = JSON.parse(localStorage.getItem("oncall-review:draft:sid-1") ?? "{}");
  expect(saved.comments).toHaveLength(1);
  expect(saved.comments[0].category).toBe("query_performance");

  // Envia revisão e vê resultado.
  const submitButtons = screen.getAllByRole("button", { name: strings.commentsPanel.submitCta });
  await user.click(submitButtons[0]!);
  await user.click(screen.getByRole("button", { name: strings.commentsPanel.submitConfirmAction }));

  expect(await screen.findByText("Consulta N+1")).toBeVisible();
  expect(screen.getByText(strings.result.toneS)).toBeVisible();
  expect(fetchSpy).toHaveBeenCalledWith(
    expect.stringContaining("/sessions/sid-1/review"),
    expect.objectContaining({ method: "POST" }),
  );
  // Rascunho limpo após envio e primeira revisão registrada no navegador.
  expect(localStorage.getItem("oncall-review:draft:sid-1")).toBeNull();
  const firstResults = JSON.parse(localStorage.getItem("oncall-review:first-results") ?? "{}");
  expect(firstResults["customer-order-history"].score).toBe(100);
  expect(firstResults["customer-order-history"].grade).toBe("S");
});

test("não sobrescreve a primeira revisão e exibe Markdown de referência sem marcação", async () => {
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
  const sessionWithDoc: SessionDetail = {
    ...MOCK_SESSION,
    files: [
      ...MOCK_SESSION.files,
      {
        path: "docs/regras.md",
        language: "markdown",
        status: "unchanged",
        additions: 0,
        deletions: 0,
        hunks: [],
        head_content: "# Regras\n\nTexto **importante** de consulta.",
      },
    ],
  };

  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    if (url.endsWith("/review") && init?.method === "POST") {
      return new Response(JSON.stringify(MOCK_RESULT), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }
    if (url.includes("/categories")) {
      return new Response(JSON.stringify(MOCK_CATEGORIES), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }
    return new Response(JSON.stringify(sessionWithDoc), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    });
  });

  const user = userEvent.setup();
  renderPage();

  const docButton = await screen.findByRole("button", { name: /docs\/regras\.md/i });
  await user.click(docButton);

  expect(screen.getByText(strings.unchangedNotice)).toBeVisible();
  expect(screen.getByRole("heading", { name: "Regras" })).toBeVisible();
  expect(screen.queryByRole("button", { name: /docs\/regras\.md, linha/i })).not.toBeInTheDocument();

  const submitButtons = screen.getAllByRole("button", { name: strings.commentsPanel.submitCta });
  await user.click(submitButtons[0]!);
  await user.click(screen.getByRole("button", { name: strings.commentsPanel.submitConfirmAction }));

  expect(await screen.findByText("Consulta N+1")).toBeVisible();
  const firstResults = JSON.parse(localStorage.getItem("oncall-review:first-results") ?? "{}");
  expect(firstResults["customer-order-history"].score).toBe(62);
  expect(firstResults["customer-order-history"].grade).toBe("B");
});

test("cancelar exclusão não chama API e gerencia foco e Esc", async () => {
  const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    const url = String(input);
    if (url.includes("/categories")) {
      return new Response(JSON.stringify(MOCK_CATEGORIES), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }
    return new Response(JSON.stringify(MOCK_SESSION), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    });
  });

  const user = userEvent.setup();
  renderPage();

  const deleteTrigger = await screen.findByRole("button", { name: "Apagar esta partida" });
  await user.click(deleteTrigger);

  expect(screen.getByText("Apagar esta partida? Não dá para desfazer.")).toBeVisible();
  const cancelBtn = screen.getByRole("button", { name: "Cancelar" });
  expect(cancelBtn).toHaveFocus();

  await user.click(cancelBtn);
  expect(screen.getByRole("button", { name: "Apagar esta partida" })).toHaveFocus();

  // Esc também cancela e devolve o foco ao gatilho.
  await user.click(screen.getByRole("button", { name: "Apagar esta partida" }));
  await user.keyboard("{Escape}");
  expect(screen.getByRole("button", { name: "Apagar esta partida" })).toHaveFocus();

  const deleteCalls = fetchSpy.mock.calls.filter(([, init]) => init?.method === "DELETE");
  expect(deleteCalls).toHaveLength(0);
});

test.each([204, 404])(
  "exclusão com status %i limpa rascunho/partida ativa, preserva primeira revisão e volta à home",
  async (status) => {
    localStorage.setItem(
      "oncall-review:active-session",
      JSON.stringify({ sessionId: "sid-1", scenarioTitle: MOCK_SESSION.title }),
    );
    localStorage.setItem(
      "oncall-review:draft:sid-1",
      JSON.stringify({ verdict: "request_changes", comments: [] }),
    );
    localStorage.setItem(
      "oncall-review:first-results",
      JSON.stringify({
        "customer-order-history": {
          score: 80,
          grade: "A",
          submittedAt: "2026-12-25T10:00:00Z",
        },
      }),
    );

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (init?.method === "DELETE") {
        return status === 204
          ? new Response(null, { status: 204 })
          : new Response(JSON.stringify({ error: "Partida não encontrada." }), {
              status: 404,
              headers: { "Content-Type": "application/json" },
            });
      }
      if (url.includes("/categories")) {
        return new Response(JSON.stringify(MOCK_CATEGORIES), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      if (url.endsWith("/scenarios")) {
        return new Response(JSON.stringify([]), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      return new Response(JSON.stringify(MOCK_SESSION), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    });

    const user = userEvent.setup();
    const { client } = renderPage();

    const deleteTrigger = await screen.findByRole("button", { name: "Apagar esta partida" });
    await user.click(deleteTrigger);
    await user.click(screen.getByRole("button", { name: "Apagar de vez" }));

    const statusBanner = await screen.findByRole("status");
    expect(statusBanner).toHaveTextContent("Partida apagada.");
    expect(localStorage.getItem("oncall-review:draft:sid-1")).toBeNull();
    expect(localStorage.getItem("oncall-review:active-session")).toBeNull();
    expect(client.getQueryData(["session", "sid-1"])).toBeUndefined();
    const firstResults = JSON.parse(localStorage.getItem("oncall-review:first-results") ?? "{}");
    expect(firstResults["customer-order-history"].score).toBe(80);
  },
);

test("exclusão com erro 500 mantém tudo e exibe erro junto do botão", async () => {
  localStorage.setItem(
    "oncall-review:active-session",
    JSON.stringify({ sessionId: "sid-1", scenarioTitle: MOCK_SESSION.title }),
  );
  localStorage.setItem(
    "oncall-review:draft:sid-1",
    JSON.stringify({ verdict: "request_changes", comments: [] }),
  );

  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    if (init?.method === "DELETE") {
      return new Response(JSON.stringify({ error: "Erro interno. Tente de novo." }), {
        status: 500,
        headers: { "Content-Type": "application/json" },
      });
    }
    if (url.includes("/categories")) {
      return new Response(JSON.stringify(MOCK_CATEGORIES), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }
    return new Response(JSON.stringify(MOCK_SESSION), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    });
  });

  const user = userEvent.setup();
  renderPage();

  const deleteTrigger = await screen.findByRole("button", { name: "Apagar esta partida" });
  await user.click(deleteTrigger);
  await user.click(screen.getByRole("button", { name: "Apagar de vez" }));

  const alert = await screen.findByRole("alert");
  expect(alert).toHaveTextContent("Erro interno. Tente de novo.");
  expect(localStorage.getItem("oncall-review:draft:sid-1")).not.toBeNull();
  expect(localStorage.getItem("oncall-review:active-session")).not.toBeNull();
  expect(screen.getByRole("button", { name: "Apagar de vez" })).toBeVisible();
});

test("botão de apagar também aparece na tela de resultado", async () => {
  const submittedSession: SessionDetail = {
    ...MOCK_SESSION,
    submitted_at: "2026-12-25T01:00:00Z",
    result: MOCK_RESULT,
  };
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    const url = String(input);
    if (url.includes("/categories")) {
      return new Response(JSON.stringify(MOCK_CATEGORIES), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }
    return new Response(JSON.stringify(submittedSession), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    });
  });

  renderPage(submittedSession);
  expect(await screen.findByText("Consulta N+1")).toBeVisible();
  expect(screen.getByRole("button", { name: "Apagar esta partida" })).toBeVisible();
});

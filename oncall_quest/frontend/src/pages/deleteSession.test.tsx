// Testes do aviso de gravação na HomePage e da exclusão de partidas (lista, replay e resumo).
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { StrictMode } from "react";
import { createMemoryRouter, RouterProvider } from "react-router-dom";
import { http, HttpResponse } from "msw";
import { routes } from "../App";
import { server } from "../mocks/server";
import {
  loadDraft,
  loadHistory,
  loadOpened,
  loadPlayerName,
  loadSession,
  recordHistory,
  saveDraft,
  saveOpened,
  savePlayerName,
  saveSession,
} from "../lib/storage";
import type { SessionRecording, Summary } from "../types";

const PRIVACY_NOTICE =
  "Suas respostas ficam gravadas para você rever a partida e para melhorar o jogo. Elas são apagadas 90 dias depois do início, ou antes, se você apagar. Não escreva dados da sua empresa nem de outras pessoas.";

function renderWithClient(path = "/") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  const view = render(
    <StrictMode>
      <QueryClientProvider client={client}>
        <RouterProvider router={router} />
      </QueryClientProvider>
    </StrictMode>,
  );
  return { client, router, ...view };
}

function seedSessionData(sessionId: string, startedAt: string, active: boolean) {
  recordHistory({
    sessionId,
    scenarioId: "natal-2026",
    stack: "python",
    startedAt,
    practiceRoundId: null,
  });
  saveDraft(sessionId, "r01", { q1: "meu rascunho" });
  saveOpened(sessionId, new Set(["dash-overview"]));
  if (active) {
    saveSession({ sessionId, scenarioId: "natal-2026", stack: "python", startedAt, practiceRoundId: null });
  }
}

const sampleRecording: SessionRecording = {
  session_id: "sess-replay",
  scenario_id: "natal-2026",
  stack: "python",
  created_at: "2026-12-27T13:57:56Z",
  practice_round_id: null,
  rounds: [],
};

const sampleSummary: Summary = {
  scenario_id: "natal-2026",
  rounds: [],
  total_score: 10,
  total_max: 20,
  grade: "C",
  report: null,
};

describe("Aviso de gravação na HomePage", () => {
  it("mostra o aviso antes da lista de cenários e sem caixa de aceite", async () => {
    renderWithClient("/");
    const notice = await screen.findByText(PRIVACY_NOTICE);
    const scenariosHeading = await screen.findByRole("heading", { name: "Cenários" });
    expect(notice.compareDocumentPosition(scenariosHeading) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
  });
});

describe("Apagar partida", () => {
  it("foca Cancelar ao abrir, cancela com clique ou Esc, devolve foco e não chama a API", async () => {
    const deleteSpy = vi.fn();
    server.use(
      http.delete("/api/sessions/:sid", () => {
        deleteSpy();
        return new HttpResponse(null, { status: 204 });
      }),
    );
    seedSessionData("sess-cancel", "2026-12-27T13:57:56Z", true);

    renderWithClient("/");
    const section = await screen.findByRole("region", { name: "Minhas partidas" });
    const trigger = await within(section).findByRole("button", { name: /Apagar A Noite em que o Natal Quase Não Chegou/i });

    await userEvent.click(trigger);
    expect(within(section).getByText("Apagar esta partida? Não dá para desfazer.")).toBeInTheDocument();
    const cancelBtn = within(section).getByRole("button", { name: "Cancelar" });
    expect(cancelBtn).toHaveFocus();

    await userEvent.click(cancelBtn);
    expect(within(section).queryByText("Apagar esta partida? Não dá para desfazer.")).not.toBeInTheDocument();
    expect(within(section).getByRole("button", { name: /Apagar A Noite em que o Natal Quase Não Chegou/i })).toHaveFocus();

    // Testa cancelar com Escape.
    await userEvent.click(within(section).getByRole("button", { name: /Apagar A Noite em que o Natal Quase Não Chegou/i }));
    await userEvent.keyboard("{Escape}");
    expect(within(section).queryByText("Apagar esta partida? Não dá para desfazer.")).not.toBeInTheDocument();
    expect(within(section).getByRole("button", { name: /Apagar A Noite em que o Natal Quase Não Chegou/i })).toHaveFocus();
    expect(deleteSpy).not.toHaveBeenCalled();
  });

  it("após 204 remove do histórico, limpa rascunhos, abertos, sessão salva e cache, e preserva nome e outras partidas", async () => {
    let resolveDelete!: () => void;
    server.use(
      http.delete("/api/sessions/:sid", async () => {
        await new Promise<void>((resolve) => {
          resolveDelete = resolve;
        });
        return new HttpResponse(null, { status: 204 });
      }),
    );

    savePlayerName("Ana");
    seedSessionData("sess-outra", "2026-12-26T10:00:00Z", false);
    seedSessionData("sess-alvo", "2026-12-27T13:57:56Z", true);

    const { client } = renderWithClient("/");
    client.setQueryData(["session", "sess-alvo"], { scenario_id: "natal-2026" });
    client.setQueryData(["recording", "sess-alvo"], { session_id: "sess-alvo" });
    client.setQueryData(["session", "sess-outra"], { scenario_id: "natal-2026" });

    const section = await screen.findByRole("region", { name: "Minhas partidas" });
    const items = within(section).getAllByRole("listitem");
    await userEvent.click(within(items[0]!).getByRole("button", { name: /Apagar/i }));
    await userEvent.click(within(items[0]!).getByRole("button", { name: "Apagar de vez" }));

    const pendingBtn = await within(section).findByRole("button", { name: "Apagando…" });
    expect(pendingBtn).toBeDisabled();

    resolveDelete();

    expect(await screen.findByRole("status")).toHaveTextContent("Partida apagada.");
    expect(screen.queryByRole("button", { name: "Retomar plantão" })).not.toBeInTheDocument();
    expect(loadSession()).toBeNull();
    expect(loadHistory().map((h) => h.sessionId)).toEqual(["sess-outra"]);
    expect(loadDraft("sess-alvo", "r01")).toEqual({});
    expect(loadOpened("sess-alvo").size).toBe(0);
    expect(loadDraft("sess-outra", "r01")).toEqual({ q1: "meu rascunho" });
    expect(loadOpened("sess-outra").has("dash-overview")).toBe(true);
    expect(loadPlayerName()).toBe("Ana");
    expect(client.getQueryData(["session", "sess-alvo"])).toBeUndefined();
    expect(client.getQueryData(["recording", "sess-alvo"])).toBeUndefined();
    expect(client.getQueryData(["session", "sess-outra"])).toEqual({ scenario_id: "natal-2026" });
  });

  it("trata 404 como partida já apagada e limpa o estado local", async () => {
    server.use(
      http.delete("/api/sessions/:sid", () =>
        HttpResponse.json({ error: "Sessão não encontrada" }, { status: 404 }),
      ),
    );
    seedSessionData("sess-404", "2026-12-27T13:57:56Z", true);

    renderWithClient("/");
    const section = await screen.findByRole("region", { name: "Minhas partidas" });
    await userEvent.click(within(section).getByRole("button", { name: /Apagar/i }));
    await userEvent.click(within(section).getByRole("button", { name: "Apagar de vez" }));

    expect(await screen.findByRole("status")).toHaveTextContent("Partida apagada.");
    expect(loadSession()).toBeNull();
    expect(loadHistory()).toHaveLength(0);
    expect(loadDraft("sess-404", "r01")).toEqual({});
    expect(loadOpened("sess-404").size).toBe(0);
    expect(screen.queryByRole("button", { name: "Retomar plantão" })).not.toBeInTheDocument();
  });

  it("em falha 500 mantém tudo e mostra o erro junto do botão", async () => {
    server.use(
      http.delete("/api/sessions/:sid", () =>
        HttpResponse.json({ error: "Falha interna no servidor." }, { status: 500 }),
      ),
    );
    seedSessionData("sess-500", "2026-12-27T13:57:56Z", true);

    renderWithClient("/");
    const section = await screen.findByRole("region", { name: "Minhas partidas" });
    await userEvent.click(within(section).getByRole("button", { name: /Apagar/i }));
    await userEvent.click(within(section).getByRole("button", { name: "Apagar de vez" }));

    expect(await within(section).findByRole("alert")).toHaveTextContent("Falha interna no servidor.");
    expect(loadSession()?.sessionId).toBe("sess-500");
    expect(loadHistory().map((h) => h.sessionId)).toEqual(["sess-500"]);
    expect(loadDraft("sess-500", "r01")).toEqual({ q1: "meu rascunho" });
    expect(loadOpened("sess-500").has("dash-overview")).toBe(true);
    expect(screen.getByRole("button", { name: "Retomar plantão" })).toBeInTheDocument();
  });

  it("apagar partida que não é a em andamento preserva a em andamento", async () => {
    server.use(
      http.delete("/api/sessions/:sid", () => new HttpResponse(null, { status: 204 })),
    );
    seedSessionData("sess-antiga", "2026-12-25T10:00:00Z", false);
    seedSessionData("sess-ativa", "2026-12-27T13:57:56Z", true);

    renderWithClient("/");
    const section = await screen.findByRole("region", { name: "Minhas partidas" });
    const items = within(section).getAllByRole("listitem");
    // A mais nova (sess-ativa) está primeiro; apagamos a segunda (sess-antiga).
    await userEvent.click(within(items[1]!).getByRole("button", { name: /Apagar/i }));
    await userEvent.click(within(items[1]!).getByRole("button", { name: "Apagar de vez" }));

    expect(await screen.findByRole("status")).toHaveTextContent("Partida apagada.");
    expect(loadSession()?.sessionId).toBe("sess-ativa");
    expect(loadHistory().map((h) => h.sessionId)).toEqual(["sess-ativa"]);
    expect(screen.getByRole("button", { name: "Retomar plantão" })).toBeInTheDocument();
  });

  it("na ReplayPage volta à home com 'Partida apagada.' sem aviso de sessão perdida nem banner", async () => {
    server.use(
      http.get("/api/sessions/sess-replay/recording", () => HttpResponse.json(sampleRecording)),
      http.get("/api/sessions/sess-replay", () =>
        HttpResponse.json({
          scenario_id: "natal-2026",
          stack: "python",
          current_round_id: null,
          completed_round_ids: [],
          total_score: 0,
          total_max: 0,
          practice_round_id: null,
        }),
      ),
      http.delete("/api/sessions/sess-replay", () => new HttpResponse(null, { status: 204 })),
    );
    seedSessionData("sess-replay", "2026-12-27T13:57:56Z", true);

    const { client } = renderWithClient("/replay/sess-replay");
    await userEvent.click(await screen.findByRole("button", { name: "Apagar esta partida" }));
    await userEvent.click(screen.getByRole("button", { name: "Apagar de vez" }));

    expect(await screen.findByRole("heading", { name: "Plantão on-call" })).toBeInTheDocument();
    expect(await screen.findByRole("status")).toHaveTextContent("Partida apagada.");
    expect(screen.queryByText(/não existe mais no servidor/i)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Retomar plantão" })).not.toBeInTheDocument();
    await waitFor(() => expect(client.getQueryData(["recording", "sess-replay"])).toBeUndefined());
    expect(loadSession()).toBeNull();
    expect(loadHistory()).toHaveLength(0);
  });

  it("na SummaryPage volta à home com 'Partida apagada.' sem banner", async () => {
    server.use(
      http.get("/api/sessions/sess-summary/summary", () => HttpResponse.json(sampleSummary)),
      http.get("/api/sessions/sess-summary", () =>
        HttpResponse.json({
          scenario_id: "natal-2026",
          stack: "python",
          current_round_id: null,
          completed_round_ids: [],
          total_score: 10,
          total_max: 20,
          practice_round_id: null,
        }),
      ),
      http.delete("/api/sessions/sess-summary", () => new HttpResponse(null, { status: 204 })),
    );
    seedSessionData("sess-summary", "2026-12-27T13:57:56Z", true);

    const { client } = renderWithClient("/summary");
    await userEvent.click(await screen.findByRole("button", { name: "Apagar esta partida" }));
    await userEvent.click(screen.getByRole("button", { name: "Apagar de vez" }));

    expect(await screen.findByRole("heading", { name: "Plantão on-call" })).toBeInTheDocument();
    expect(await screen.findByRole("status")).toHaveTextContent("Partida apagada.");
    expect(screen.queryByRole("button", { name: "Retomar plantão" })).not.toBeInTheDocument();
    await waitFor(() => expect(client.getQueryData(["summary", "sess-summary"])).toBeUndefined());
    expect(loadSession()).toBeNull();
    expect(loadHistory()).toHaveLength(0);
  });
});

// Testes da tela da rodada em turnos (grafo), cronômetro opcional e preservação da rodada linear.
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, vi } from "vitest";
import { http, HttpResponse } from "msw";
import { saveTimerEnabled } from "../lib/storage";
import { server } from "../mocks/server";
import { renderApp } from "../test/render";

/** Inicia o cenário piloto em turnos pela tela inicial. */
async function startGraphRound() {
  renderApp("/");
  const buttons = await screen.findAllByRole("button", { name: "Iniciar plantão" });
  await userEvent.click(buttons[1]!);
  await screen.findByRole("heading", { name: "Triagem" });
}

describe("GraphRound", () => {
  it("renders transcript and actions from turn state", async () => {
    await startGraphRound();

    expect(await screen.findByText(/CRÍTICO: 18% de 5xx na API/)).toBeInTheDocument();
    expect(screen.getByText(/Preciso de um status em uns 10 minutos/)).toBeInTheDocument();

    const artifactList = screen.getByRole("list", { name: "Artefatos" });
    expect(within(artifactList).getByRole("button", { name: /Visão geral/ })).toBeInTheDocument();
    expect(within(artifactList).getByRole("button", { name: /#plantao/ })).toBeInTheDocument();
    expect(within(artifactList).queryByRole("button", { name: /Sentry/ })).not.toBeInTheDocument();

    expect(screen.getByRole("button", { name: "Abrir o Sentry" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Responder ao Rafael" })).toBeInTheDocument();
  });

  it("reply sends text and shows next state", async () => {
    await startGraphRound();
    await screen.findByRole("button", { name: "Abrir o Sentry" });

    await userEvent.click(screen.getByRole("button", { name: "Abrir o Sentry" }));
    expect(await screen.findByText("Você: Abrir o Sentry")).toBeInTheDocument();
    const artifactList = screen.getByRole("list", { name: "Artefatos" });
    expect(within(artifactList).getByRole("button", { name: /Sentry/ })).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Responder ao Rafael" }));
    const textarea = screen.getByRole("textbox", { name: /O que você diz ao Rafael/ });
    await userEvent.type(textarea, "Talvez seja lentidão na rede");
    await userEvent.click(screen.getByRole("button", { name: "Enviar" }));

    expect(await screen.findByText("Talvez seja lentidão na rede")).toBeInTheDocument();
    expect(await screen.findByText(/Isso ainda está vago/)).toBeInTheDocument();
  });

  it("shows final messages before result", async () => {
    await startGraphRound();
    await screen.findByRole("button", { name: "Abrir o Sentry" });

    await userEvent.click(screen.getByRole("button", { name: "Abrir o Sentry" }));
    const artifactList = await screen.findByRole("list", { name: "Artefatos" });
    await userEvent.click(await within(artifactList).findByRole("button", { name: /Sentry/ }));
    expect(await screen.findByText("1 de 4 artefatos abertos")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Responder ao Rafael" }));
    await userEvent.type(screen.getByRole("textbox", { name: /O que você diz ao Rafael/ }), "O pool de conexões esgotou");
    await userEvent.click(screen.getByRole("button", { name: "Enviar" }));

    expect(await screen.findByText(/Faz total sentido\. Vamos segurar o HPA e atacar o pool\./)).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "O que você faz?" })).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/Nota [SABC]/)).not.toBeInTheDocument();

    const seeResult = screen.getByRole("button", { name: "Ver resultado" });
    await userEvent.click(seeResult);
    expect(await screen.findByLabelText("Nota S")).toBeInTheDocument();
  });

  it("shows result with ending badge", async () => {
    await startGraphRound();
    await screen.findByRole("button", { name: "Abrir o Sentry" });

    await userEvent.click(screen.getByRole("button", { name: "Abrir o Sentry" }));
    const artifactList = await screen.findByRole("list", { name: "Artefatos" });
    await userEvent.click(await within(artifactList).findByRole("button", { name: /Sentry/ }));
    expect(await screen.findByText("1 de 4 artefatos abertos")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Responder ao Rafael" }));
    await userEvent.type(screen.getByRole("textbox", { name: /O que você diz ao Rafael/ }), "O pool de conexões esgotou");
    await userEvent.click(screen.getByRole("button", { name: "Enviar" }));
    await userEvent.click(await screen.findByRole("button", { name: "Ver resultado" }));

    expect(await screen.findByLabelText("Nota S")).toBeInTheDocument();
    expect(screen.getByText("Desfecho bom")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Diagnóstico certeiro" })).toBeInTheDocument();
  });

  it("linear round still uses question form", async () => {
    renderApp("/");
    const buttons = await screen.findAllByRole("button", { name: "Iniciar plantão" });
    await userEvent.click(buttons[0]!);
    await screen.findByRole("heading", { name: "Triagem" });

    expect(screen.getByRole("form", { name: "Perguntas da rodada" })).toBeInTheDocument();
    expect(screen.getAllByRole("textbox")).toHaveLength(3);
  });
});

describe("GraphRound optional timer", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  async function startPiloto() {
    renderApp("/");
    const buttons = await screen.findAllByRole("button", { name: "Iniciar plantão" });
    await userEvent.click(buttons[1]!);
    await screen.findByRole("button", { name: "Responder ao Rafael" });
  }

  function sendReply(text: string) {
    fireEvent.click(screen.getByRole("button", { name: "Responder ao Rafael" }));
    fireEvent.change(screen.getByRole("textbox", { name: /O que você diz ao Rafael/ }), {
      target: { value: text },
    });
    fireEvent.click(screen.getByRole("button", { name: "Enviar" }));
  }

  it("starts countdown from turn timer", async () => {
    saveTimerEnabled(true);
    await startPiloto();
    vi.useFakeTimers({ shouldAdvanceTime: true });

    sendReply("Me dá 2 minutos");
    expect(await screen.findByText("⏱ 2:00")).toBeInTheDocument();

    await act(async () => {
      vi.advanceTimersByTime(1000);
    });
    expect(screen.getByText("⏱ 1:59")).toBeInTheDocument();
  });

  it("uses seconds from server timer", async () => {
    saveTimerEnabled(true);
    await startPiloto();
    vi.useFakeTimers({ shouldAdvanceTime: true });

    sendReply("Segura 30 segundos");
    expect(await screen.findByText("⏱ 0:30")).toBeInTheDocument();

    await act(async () => {
      vi.advanceTimersByTime(30_000);
    });
    expect(screen.queryByText(/⏱ \d+:\d{2}/)).not.toBeInTheDocument();
    expect(screen.getByText(/E aí, alguma novidade\? O comercial está cobrando\./)).toBeInTheDocument();
  });

  it("nudge appears after expiry", async () => {
    saveTimerEnabled(true);
    await startPiloto();
    vi.useFakeTimers({ shouldAdvanceTime: true });

    sendReply("Me dá 2 minutos");
    expect(await screen.findByText("⏱ 2:00")).toBeInTheDocument();

    await act(async () => {
      vi.advanceTimersByTime(120_000);
    });
    expect(screen.queryByText(/⏱ \d+:\d{2}/)).not.toBeInTheDocument();
    expect(screen.getByText(/E aí, alguma novidade\? O comercial está cobrando\./)).toBeInTheDocument();
    expect(screen.getByText("local")).toBeInTheDocument();
  });

  it("investigate keeps the timer running", async () => {
    saveTimerEnabled(true);
    await startPiloto();
    vi.useFakeTimers({ shouldAdvanceTime: true });

    sendReply("Me dá 2 minutos");
    expect(await screen.findByText("⏱ 2:00")).toBeInTheDocument();

    await act(async () => {
      vi.advanceTimersByTime(5000);
    });
    expect(screen.getByText("⏱ 1:55")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Abrir o Sentry" }));
    expect(await screen.findByText("Você: Abrir o Sentry")).toBeInTheDocument();
    expect(screen.getByText(/⏱ 1:5[0-5]/)).toBeInTheDocument();

    await act(async () => {
      vi.advanceTimersByTime(115_000);
    });
    expect(screen.queryByText(/⏱ \d+:\d{2}/)).not.toBeInTheDocument();
    expect(screen.getByText(/E aí, alguma novidade\? O comercial está cobrando\./)).toBeInTheDocument();
  });

  it("reply or choice cancels the timer", async () => {
    saveTimerEnabled(true);
    await startPiloto();
    vi.useFakeTimers({ shouldAdvanceTime: true });

    sendReply("Me dá 2 minutos");
    expect(await screen.findByText("⏱ 2:00")).toBeInTheDocument();

    sendReply("Ainda estou investigando");

    expect(await screen.findByText(/Isso ainda está vago/)).toBeInTheDocument();
    expect(screen.queryByText(/⏱ \d+:\d{2}/)).not.toBeInTheDocument();

    await act(async () => {
      vi.advanceTimersByTime(120_000);
    });
    expect(screen.queryByText(/E aí, alguma novidade/)).not.toBeInTheDocument();
  });

  it("no timer when toggle is off", async () => {
    await startPiloto();
    vi.useFakeTimers({ shouldAdvanceTime: true });

    sendReply("Me dá 2 minutos");
    expect(await screen.findByText(/Fechado, tô aqui na linha/)).toBeInTheDocument();
    expect(screen.queryByText(/⏱ \d+:\d{2}/)).not.toBeInTheDocument();

    await act(async () => {
      vi.advanceTimersByTime(120_000);
    });
    expect(screen.queryByText(/E aí, alguma novidade/)).not.toBeInTheDocument();
  });

  it("toggle persists in localStorage and local nudge disappears on reload", async () => {
    const first = renderApp("/");
    const headerToggle = await screen.findByRole("switch", { name: /Jogar com cronômetro/i });
    expect(headerToggle).toHaveAttribute("aria-checked", "false");
    await userEvent.click(headerToggle);
    expect(localStorage.getItem("oncall.timer")).toBe("true");

    const buttons = await screen.findAllByRole("button", { name: "Iniciar plantão" });
    await userEvent.click(buttons[1]!);
    await screen.findByRole("button", { name: "Responder ao Rafael" });

    vi.useFakeTimers({ shouldAdvanceTime: true });
    sendReply("Me dá 2 minutos");
    expect(await screen.findByText("⏱ 2:00")).toBeInTheDocument();

    await act(async () => {
      vi.advanceTimersByTime(120_000);
    });
    expect(screen.getByText(/E aí, alguma novidade/)).toBeInTheDocument();
    vi.useRealTimers();
    first.unmount();

    renderApp("/play");
    expect(await screen.findByRole("switch", { name: /Jogar com cronômetro/i })).toHaveAttribute("aria-checked", "true");
    expect(await screen.findByText(/Fechado, tô aqui na linha/)).toBeInTheDocument();
    expect(screen.queryByText(/E aí, alguma novidade/)).not.toBeInTheDocument();
  });

  it("shows discreet notice for fallback, key_expired and key_invalid, and nothing for off/ok", async () => {
    await startGraphRound();
    await screen.findByRole("button", { name: "Responder ao Rafael" });

    // off: sem aviso
    expect(screen.queryByText(/O Rafael está sem o LLM agora/)).not.toBeInTheDocument();
    expect(screen.queryByText(/nova chave/i)).not.toBeInTheDocument();

    // fallback
    const baseTranscript = [
      { seq: 0, kind: "message", from: "pagerduty", text: "CRÍTICO" },
      { seq: 1, kind: "message", from: "rafael", text: "Preciso de um status." },
    ];
    server.use(
      http.post("/api/sessions/:sid/rounds/:rid/turns", () =>
        HttpResponse.json({
          node_id: "n-alerta",
          clock: "21h07",
          transcript: [...baseTranscript, { seq: 2, kind: "player", from: "player", text: "Talvez rede" }],
          artifacts: [],
          actions: [{ id: "a-status", kind: "reply", label: "Responder ao Rafael", prompt: "O que você diz ao Rafael?", max_chars: 800 }],
          timer: null,
          llm_status: "fallback",
          result: null,
        }),
      ),
    );
    await userEvent.click(screen.getByRole("button", { name: "Responder ao Rafael" }));
    await userEvent.type(screen.getByRole("textbox", { name: /O que você diz ao Rafael/ }), "Talvez rede");
    await userEvent.click(screen.getByRole("button", { name: "Enviar" }));
    expect(await screen.findByText("O Rafael está sem o LLM agora; seguindo o roteiro.")).toBeInTheDocument();

    // key_expired
    server.use(
      http.post("/api/sessions/:sid/rounds/:rid/turns", () =>
        HttpResponse.json({
          node_id: "n-alerta",
          clock: "21h07",
          transcript: [
            ...baseTranscript,
            { seq: 2, kind: "player", from: "player", text: "Talvez rede" },
            { seq: 3, kind: "player", from: "player", text: "Talvez rede 2" },
          ],
          artifacts: [],
          actions: [{ id: "a-status", kind: "reply", label: "Responder ao Rafael", prompt: "O que você diz ao Rafael?", max_chars: 800 }],
          timer: null,
          llm_status: "key_expired",
          result: null,
        }),
      ),
    );
    await userEvent.click(screen.getByRole("button", { name: "Responder ao Rafael" }));
    await userEvent.type(screen.getByRole("textbox", { name: /O que você diz ao Rafael/ }), "Talvez rede 2");
    await userEvent.click(screen.getByRole("button", { name: "Enviar" }));
    expect(await screen.findByText(/expirou.*nova chave/i)).toBeInTheDocument();

    // key_invalid
    server.use(
      http.post("/api/sessions/:sid/rounds/:rid/turns", () =>
        HttpResponse.json({
          node_id: "n-alerta",
          clock: "21h07",
          transcript: [
            ...baseTranscript,
            { seq: 2, kind: "player", from: "player", text: "Talvez rede" },
            { seq: 3, kind: "player", from: "player", text: "Talvez rede 2" },
            { seq: 4, kind: "player", from: "player", text: "Talvez rede 3" },
          ],
          artifacts: [],
          actions: [{ id: "a-status", kind: "reply", label: "Responder ao Rafael", prompt: "O que você diz ao Rafael?", max_chars: 800 }],
          timer: null,
          llm_status: "key_invalid",
          result: null,
        }),
      ),
    );
    await userEvent.click(screen.getByRole("button", { name: "Responder ao Rafael" }));
    await userEvent.type(screen.getByRole("textbox", { name: /O que você diz ao Rafael/ }), "Talvez rede 3");
    await userEvent.click(screen.getByRole("button", { name: "Enviar" }));
    expect(await screen.findByText(/recusada.*nova chave/i)).toBeInTheDocument();

    // ok: sem aviso
    server.use(
      http.post("/api/sessions/:sid/rounds/:rid/turns", () =>
        HttpResponse.json({
          node_id: "n-alerta",
          clock: "21h07",
          transcript: [
            ...baseTranscript,
            { seq: 2, kind: "player", from: "player", text: "Talvez rede" },
            { seq: 3, kind: "player", from: "player", text: "Talvez rede 2" },
            { seq: 4, kind: "player", from: "player", text: "Talvez rede 3" },
            { seq: 5, kind: "player", from: "player", text: "Talvez rede 4" },
          ],
          artifacts: [],
          actions: [{ id: "a-status", kind: "reply", label: "Responder ao Rafael", prompt: "O que você diz ao Rafael?", max_chars: 800 }],
          timer: null,
          llm_status: "ok",
          result: null,
        }),
      ),
    );
    await userEvent.click(screen.getByRole("button", { name: "Responder ao Rafael" }));
    await userEvent.type(screen.getByRole("textbox", { name: /O que você diz ao Rafael/ }), "Talvez rede 4");
    await userEvent.click(screen.getByRole("button", { name: "Enviar" }));
    await waitFor(() => {
      expect(screen.queryByText(/O Rafael está sem o LLM agora/)).not.toBeInTheDocument();
      expect(screen.queryByText(/nova chave/i)).not.toBeInTheDocument();
    });
  });
});

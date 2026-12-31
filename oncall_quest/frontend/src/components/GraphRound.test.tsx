// Testes da tela da rodada em turnos (grafo), cronômetro opcional e preservação da rodada linear.
import { act, fireEvent, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, vi } from "vitest";
import { saveTimerEnabled } from "../lib/storage";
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

  it("answers probe with free text", async () => {
    await startGraphRound();
    await screen.findByRole("button", { name: "Abrir o Sentry" });

    await userEvent.click(screen.getByRole("button", { name: "Abrir o Sentry" }));
    const artifactList = await screen.findByRole("list", { name: "Artefatos" });
    await userEvent.click(await within(artifactList).findByRole("button", { name: /Sentry/ }));
    expect(await screen.findByText("1 de 4 artefatos abertos")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Responder ao Rafael" }));
    await userEvent.type(screen.getByRole("textbox", { name: /O que você diz ao Rafael/ }), "Deu timeout no banco");
    await userEvent.click(screen.getByRole("button", { name: "Enviar" }));

    expect(await screen.findByText(/Além do timeout no Sentry, o que exatamente está esgotando\?/)).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "O que você faz?" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Ver resultado" })).not.toBeInTheDocument();

    const probeInput = screen.getByRole("textbox", { name: "Responder ao Rafael" });
    expect(probeInput).toHaveAttribute("maxLength", "800");
    await userEvent.type(probeInput, "O pool de conexões esgotou");
    await userEvent.click(screen.getByRole("button", { name: "Enviar" }));

    expect(await screen.findByText(/Faz total sentido\. Vamos segurar o HPA e atacar o pool\./)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Ver resultado" }));
    expect(await screen.findByLabelText("Nota S")).toBeInTheDocument();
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
});

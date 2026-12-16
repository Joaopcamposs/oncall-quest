// Testes da tela da rodada em turnos (grafo) e preservação da rodada linear.
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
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

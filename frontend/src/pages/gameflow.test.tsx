// Fluxo completo do jogo contra a API simulada, incluindo partida perdida (404 de sessão).
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { server } from "../mocks/server";
import { renderApp } from "../test/render";
import { saveOpened } from "../lib/storage";

describe("fluxo do jogo", () => {
  it("lista cenários e inicia o plantão guardando a sessão", async () => {
    renderApp("/");
    await userEvent.click(await screen.findByRole("button", { name: "Iniciar plantão" }));
    expect(await screen.findByRole("heading", { name: "Triagem" })).toBeInTheDocument();
    expect(JSON.parse(localStorage.getItem("oncall-quest:session")!).sessionId).toMatch(/^mock-/);
  });

  it("mostra erro quando a lista de cenários falha", async () => {
    server.use(http.get("/api/scenarios", () => HttpResponse.json({ error: "boom" }, { status: 500 })));
    renderApp("/");
    expect(await screen.findByRole("alert")).toHaveTextContent("boom");
  });

  it("abre artefato uma vez só, marca como aberto, envia respostas e mostra resultado", async () => {
    const opens: string[] = [];
    server.use(
      http.post("/api/sessions/:sid/artifacts/:aid/open", ({ params }) => {
        opens.push(params.aid as string);
        return new HttpResponse(null, { status: 204 });
      }),
    );
    renderApp("/");
    await userEvent.click(await screen.findByRole("button", { name: "Iniciar plantão" }));
    await screen.findByRole("heading", { name: "Triagem" });

    const artifactList = screen.getByRole("list", { name: "Artefatos" });
    const stack = within(artifactList).getByRole("button", { name: /Sentry/ });
    await userEvent.click(stack);
    await userEvent.click(within(artifactList).getByRole("button", { name: /recomendacoes/ }));
    await userEvent.click(stack); // reabrir não deve chamar a API de novo
    expect(screen.getByText("2 de 6 artefatos abertos")).toBeInTheDocument();
    await waitFor(() => expect(opens).toEqual(["stacktrace-sentry", "code-recomendacoes"]));
    expect(within(artifactList).getAllByText("já aberto").length).toBe(2);

    const submit = screen.getByRole("button", { name: "Enviar respostas" });
    expect(submit).toBeDisabled();
    for (const ta of screen.getAllByRole("textbox")) await userEvent.type(ta, "o pool de conexões esgotou");
    expect(screen.getAllByText(/\/1500|\/1000/).length).toBe(3);
    await userEvent.click(submit);

    expect(await screen.findByLabelText(/Nota [SABC]/)).toBeInTheDocument();
    expect(screen.getByText(/pontos$/)).toBeInTheDocument();
    expect(screen.getByText(/Identificou esgotamento do pool/)).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Próxima rodada" }));
    expect(await screen.findByRole("heading", { name: "Estancar o sangramento" })).toBeInTheDocument();
  });

  it("abre o glossário e filtra por busca", async () => {
    renderApp("/");
    await userEvent.click(await screen.findByRole("button", { name: "Iniciar plantão" }));
    await screen.findByRole("heading", { name: "Triagem" });
    await userEvent.click(screen.getByRole("button", { name: /Glossário/ }));
    const dialog = await screen.findByRole("dialog", { name: "Glossário" });
    await waitFor(() => expect(within(dialog).getByText("Pod")).toBeInTheDocument());
    await userEvent.type(within(dialog).getByRole("searchbox"), "autoscaler");
    expect(within(dialog).getByText("HPA")).toBeInTheDocument();
    expect(within(dialog).queryByText("Pod")).not.toBeInTheDocument();
  });

  it("resumo final após terminar todas as rodadas e jogar de novo", async () => {
    renderApp("/");
    await userEvent.click(await screen.findByRole("button", { name: "Iniciar plantão" }));
    for (const title of ["Triagem", "Estancar o sangramento"]) {
      await screen.findByRole("heading", { name: title });
      for (const ta of screen.getAllByRole("textbox")) await userEvent.type(ta, "pool");
      await userEvent.click(screen.getByRole("button", { name: "Enviar respostas" }));
      await userEvent.click(await screen.findByRole("button", { name: /Próxima rodada|Ver resumo final/ }));
    }
    expect(await screen.findByText("Plantão encerrado")).toBeInTheDocument();
    expect(screen.getByText("Rodada 2: Estancar o sangramento")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Jogar de novo" }));
    expect(await screen.findByRole("heading", { name: "Plantão on-call" })).toBeInTheDocument();
    expect(localStorage.getItem("oncall-quest:session")).toBeNull();
  });

  it("troca a logo e o tema pelo botão do cabeçalho", async () => {
    renderApp("/");
    const logo = await screen.findByRole("img", { name: "OnCall Quest" });
    const darkSrc = logo.getAttribute("src");
    await userEvent.click(screen.getByRole("button", { name: "Tema claro" }));
    expect(document.documentElement.dataset.theme).toBe("light");
    expect(screen.getByRole("img", { name: "OnCall Quest" }).getAttribute("src")).not.toBe(darkSrc);
    document.documentElement.removeAttribute("data-theme");
  });
});

describe("partida perdida (404 de sessão)", () => {
  function seedGhostSession() {
    localStorage.setItem("oncall-quest:session", JSON.stringify({ sessionId: "fantasma", scenarioId: "natal-2026" }));
    saveOpened("fantasma", new Set(["stacktrace-sentry"]));
  }

  it("na rodada: limpa sessão e artefatos abertos e oferece recomeçar", async () => {
    seedGhostSession();
    renderApp("/play");
    expect(await screen.findByRole("heading", { name: "Partida não encontrada" })).toBeInTheDocument();
    expect(localStorage.getItem("oncall-quest:session")).toBeNull();
    expect(localStorage.getItem("oncall-quest:opened:fantasma")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Recomeçar" }));
    expect(await screen.findByRole("heading", { name: "Plantão on-call" })).toBeInTheDocument();
    expect(screen.queryByText(/Você tem um plantão em andamento/)).not.toBeInTheDocument();
  });

  it("no resumo: mesma saída, sem laço de erro", async () => {
    seedGhostSession();
    renderApp("/summary");
    expect(await screen.findByRole("heading", { name: "Partida não encontrada" })).toBeInTheDocument();
    expect(localStorage.getItem("oncall-quest:session")).toBeNull();
  });

  it("ao enviar respostas: sessão que sumiu no meio da rodada cai na tela de recomeço", async () => {
    renderApp("/");
    await userEvent.click(await screen.findByRole("button", { name: "Iniciar plantão" }));
    await screen.findByRole("heading", { name: "Triagem" });
    server.use(
      http.post("/api/sessions/:sid/rounds/:rid/answers", () => HttpResponse.json({ error: "Sessão não encontrada" }, { status: 404 })),
    );
    for (const ta of screen.getAllByRole("textbox")) await userEvent.type(ta, "pool");
    await userEvent.click(screen.getByRole("button", { name: "Enviar respostas" }));
    expect(await screen.findByRole("heading", { name: "Partida não encontrada" })).toBeInTheDocument();
    expect(localStorage.getItem("oncall-quest:session")).toBeNull();
  });
});

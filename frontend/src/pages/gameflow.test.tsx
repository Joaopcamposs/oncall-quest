// Fluxo completo do jogo contra a API simulada, incluindo partida perdida (404 de sessão).
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { server } from "../mocks/server";
import { renderApp } from "../test/render";
import { api } from "../api/client";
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

  it("mostra o resultado do topo e só sai dele quando a próxima rodada está pronta", async () => {
    renderApp("/");
    await userEvent.click(await screen.findByRole("button", { name: "Iniciar plantão" }));
    await screen.findByRole("heading", { name: "Triagem" });
    for (const ta of screen.getAllByRole("textbox")) await userEvent.type(ta, "pool");
    expect(window.scrollTo).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "Enviar respostas" }));
    const next = await screen.findByRole("button", { name: "Próxima rodada" });
    expect(window.scrollTo).toHaveBeenCalledWith(0, 0);

    let release = () => {};
    const gate = new Promise<void>((resolve) => { release = resolve; });
    server.use(http.get("/api/sessions/:sid", async () => { await gate; }, { once: true }));
    await userEvent.click(next);
    expect(screen.getByRole("heading", { name: "Critérios" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Triagem" })).not.toBeInTheDocument();
    release();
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
    expect(screen.getByText((_, el) => el?.tagName === "P" && el.textContent === "Rodada 2: Estancar o sangramento")).toBeInTheDocument();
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

describe("teclado virtual", () => {
  it("traz o campo em foco para a área visível quando a tela encolhe", async () => {
    const viewport = new EventTarget();
    vi.stubGlobal("visualViewport", viewport);
    const scroll = vi.fn();
    Element.prototype.scrollIntoView = scroll;
    renderApp("/");
    await userEvent.click(await screen.findByRole("button", { name: "Iniciar plantão" }));
    await screen.findByRole("heading", { name: "Triagem" });

    viewport.dispatchEvent(new Event("resize"));
    expect(scroll).not.toHaveBeenCalled(); // sem campo em foco, não mexe na rolagem

    const field = screen.getAllByRole("textbox")[1]!;
    field.focus();
    viewport.dispatchEvent(new Event("resize"));
    expect(scroll.mock.contexts).toEqual([field]);
    vi.unstubAllGlobals();
    Reflect.deleteProperty(Element.prototype, "scrollIntoView");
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

/** Inicia o plantão pela tela inicial e espera a rodada 1. */
async function startRound() {
  renderApp("/");
  await userEvent.click(await screen.findByRole("button", { name: "Iniciar plantão" }));
  await screen.findByRole("heading", { name: "Triagem" });
}

describe("abas da rodada no celular", () => {
  it("tem Caso, Investigar e Responder, com todos os painéis montados e navegação por setas", async () => {
    await startRound();
    const tabs = within(screen.getByRole("tablist", { name: "Seções da rodada" })).getAllByRole("tab");
    expect(tabs.map((t) => t.textContent)).toEqual(["Caso", "Investigar", "Responder"]);
    expect(tabs[0]).toHaveAttribute("aria-selected", "true");
    // todos montados: o formulário existe mesmo com a aba Caso ativa
    expect(document.querySelectorAll('[role="tabpanel"]')).toHaveLength(3);
    expect(document.getElementById("panel-answer")).toHaveAttribute("data-active", "false");

    tabs[0]!.focus();
    await userEvent.keyboard("{ArrowRight}");
    expect(tabs[1]).toHaveAttribute("aria-selected", "true");
    expect(tabs[1]).toHaveFocus();
    expect(document.getElementById("panel-investigate")).toHaveAttribute("data-active", "true");
    await userEvent.keyboard("{ArrowRight}{ArrowRight}");
    expect(tabs[0]).toHaveAttribute("aria-selected", "true");
    await userEvent.keyboard("{End}");
    expect(tabs[2]).toHaveAttribute("aria-selected", "true");
  });

  it("não perde o que foi digitado nem o artefato aberto ao trocar de aba", async () => {
    await startRound();
    await userEvent.click(screen.getByRole("tab", { name: "Responder" }));
    const [first] = screen.getAllByRole("textbox");
    await userEvent.type(first!, "minha hipótese");
    await userEvent.click(screen.getByRole("tab", { name: "Investigar" }));
    await userEvent.click(within(screen.getByRole("list", { name: "Artefatos" })).getByRole("button", { name: /Sentry/ }));
    expect(screen.getByRole("button", { name: /Voltar à lista/ })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: "Responder" }));
    await userEvent.click(screen.getByRole("tab", { name: "Investigar" }));
    expect(screen.getByRole("article", { name: "Sentry: QueuePool limit" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Voltar à lista/ }));
    expect(screen.getByRole("list", { name: "Artefatos" })).toBeInTheDocument();
    expect(first).toHaveValue("minha hipótese");
  });

  it("mostra crase como código inline no título do artefato", async () => {
    await startRound();
    const item = within(screen.getByRole("list", { name: "Artefatos" })).getByRole("button", { name: /Sentry/ });
    expect(within(item).getByText("QueuePool").tagName).toBe("CODE");
    expect(item).not.toHaveTextContent("`");
  });
});

describe("registro de abertura de artefato", () => {
  it("só marca como aberto quando o servidor confirma, e tenta de novo em falha", async () => {
    let calls = 0;
    server.use(
      http.post("/api/sessions/:sid/artifacts/:aid/open", () => {
        calls += 1;
        return calls === 1 ? HttpResponse.json({ error: "instável" }, { status: 500 }) : new HttpResponse(null, { status: 204 });
      }),
    );
    await startRound();
    await userEvent.click(within(screen.getByRole("list", { name: "Artefatos" })).getByRole("button", { name: /Sentry/ }));
    expect(screen.getByText("0 de 6 artefatos abertos")).toBeInTheDocument();
    expect(await screen.findByText("1 de 6 artefatos abertos")).toBeInTheDocument();
    expect(calls).toBe(2); // 1 falha + 1 sucesso, mesmo em StrictMode
  });

  it("ao enviar, espera a abertura pendente e não envia se ela não for registrada", async () => {
    let answered = 0;
    server.use(
      http.post("/api/sessions/:sid/artifacts/:aid/open", () => HttpResponse.json({ error: "fora do ar" }, { status: 503 })),
      http.post("/api/sessions/:sid/rounds/:rid/answers", () => {
        answered += 1;
        return HttpResponse.json({ error: "não deveria chegar" }, { status: 500 });
      }),
    );
    await startRound();
    await userEvent.click(within(screen.getByRole("list", { name: "Artefatos" })).getByRole("button", { name: /Sentry/ }));
    await userEvent.click(screen.getByRole("tab", { name: "Responder" }));
    for (const ta of screen.getAllByRole("textbox")) await userEvent.type(ta, "pool");
    await userEvent.click(screen.getByRole("button", { name: "Enviar respostas" }));
    expect(await screen.findByRole("alert", {}, { timeout: 4000 })).toHaveTextContent(/registrar os artefatos/);
    expect(answered).toBe(0);
    expect(screen.getAllByRole("textbox")[0]).toHaveValue("pool"); // nada se perde
  }, 10000);
});

describe("rascunho das respostas", () => {
  it("restaura ao recarregar e apaga ao concluir a rodada", async () => {
    const first = renderApp("/");
    await userEvent.click(await screen.findByRole("button", { name: "Iniciar plantão" }));
    await screen.findByRole("heading", { name: "Triagem" });
    await userEvent.click(screen.getByRole("tab", { name: "Responder" }));
    await userEvent.type(screen.getAllByRole("textbox")[0]!, "rascunho do pool");
    const sid = JSON.parse(localStorage.getItem("oncall-quest:session")!).sessionId as string;
    expect(JSON.parse(localStorage.getItem(`oncall-quest:draft:${sid}:r01`)!)).toMatchObject({ q1: "rascunho do pool" });
    first.unmount();

    renderApp("/play"); // "recarregou a página"
    await screen.findByRole("heading", { name: "Triagem" });
    expect(screen.getAllByRole("textbox")[0]).toHaveValue("rascunho do pool");

    for (const ta of screen.getAllByRole("textbox")) await userEvent.type(ta, " pool");
    await userEvent.click(screen.getByRole("button", { name: "Enviar respostas" }));
    await screen.findByLabelText(/Nota [SABC]/);
    expect(localStorage.getItem(`oncall-quest:draft:${sid}:r01`)).toBeNull();
  });

  it("clearSession apaga os rascunhos da sessão", async () => {
    localStorage.setItem("oncall-quest:session", JSON.stringify({ sessionId: "s1", scenarioId: "x" }));
    localStorage.setItem("oncall-quest:draft:s1:r01", "{}");
    localStorage.setItem("oncall-quest:draft:s2:r01", "{}");
    const { clearSession } = await import("../lib/storage");
    clearSession();
    expect(localStorage.getItem("oncall-quest:draft:s1:r01")).toBeNull();
    expect(localStorage.getItem("oncall-quest:draft:s2:r01")).not.toBeNull();
  });
});

describe("409 ao enviar (rodada já respondida)", () => {
  it("recarrega a sessão, avisa e segue para a rodada atual", async () => {
    await startRound();
    const sid = JSON.parse(localStorage.getItem("oncall-quest:session")!).sessionId as string;
    // o servidor já recebeu a resposta (a conexão caiu antes de a tela saber)
    await api.submitAnswers(sid, "r01", { q1: "pool", q2: "pool", q3: "pool" });
    await userEvent.click(screen.getByRole("tab", { name: "Responder" }));
    for (const ta of screen.getAllByRole("textbox")) await userEvent.type(ta, "pool");
    await userEvent.click(screen.getByRole("button", { name: "Enviar respostas" }));
    expect(await screen.findByRole("heading", { name: "Estancar o sangramento" })).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent(/já tinha sido respondida/);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});


// Testes da escolha e exibição de stack por linguagem (Home, partida, resumo e glossário).
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { server } from "../mocks/server";
import { renderApp } from "../test/render";
import { loadStack, saveStack } from "../lib/storage";

describe("stacks por linguagem", () => {
  it("mostra um botão por stack no card e envia a stack escolhida ao iniciar", async () => {
    let sentBody: unknown = null;
    server.use(
      http.post("/api/sessions", async ({ request }) => {
        sentBody = await request.json();
        return HttpResponse.json({ session_id: "s-java", current_round_id: "r01" }, { status: 201 });
      }),
    );

    renderApp("/");
    const groups = await screen.findAllByRole("radiogroup", { name: "Linguagem da quest" });
    const firstCardGroup = groups[0]!;
    const radios = within(firstCardGroup).getAllByRole("radio");
    expect(radios.length).toBeGreaterThanOrEqual(2);
    expect(within(firstCardGroup).getByRole("radio", { name: "Python · FastAPI" })).toBeChecked();

    const javaRadio = within(firstCardGroup).getByRole("radio", { name: "Java · Spring Boot" });
    await userEvent.click(javaRadio);
    expect(javaRadio).toBeChecked();
    expect(loadStack()).toBe("java");

    const startButtons = screen.getAllByRole("button", { name: "Iniciar plantão" });
    await userEvent.click(startButtons[0]!);

    await waitFor(() => expect(sentBody).toEqual({ scenario_id: "natal-2026", stack: "java" }));
  });

  it("seleciona a primeira stack quando a stack salva não existe na lista do cenário", async () => {
    saveStack("rust");
    renderApp("/");
    const groups = await screen.findAllByRole("radiogroup", { name: "Linguagem da quest" });
    const firstCardGroup = groups[0]!;
    expect(within(firstCardGroup).getByRole("radio", { name: "Python · FastAPI" })).toBeChecked();
  });

  it("cenário com uma stack não renderiza o radiogroup 'Linguagem da quest' e envia a primeira stack ao iniciar", async () => {
    let sentBody: unknown = null;
    server.use(
      http.get("/api/scenarios", () =>
        HttpResponse.json([
          {
            id: "linear-unico",
            title: "Cenário linear",
            summary: "Apenas uma stack",
            difficulty: "facil",
            estimated_minutes: 10,
            tags: ["postgres"],
            rounds_count: 1,
            stacks: [{ id: "python", label: "Python · FastAPI" }],
          },
        ]),
      ),
      http.post("/api/sessions", async ({ request }) => {
        sentBody = await request.json();
        return HttpResponse.json({ session_id: "s-one", current_round_id: "r01" }, { status: 201 });
      }),
    );

    renderApp("/");
    expect(await screen.findByRole("heading", { name: "Cenário linear" })).toBeInTheDocument();
    expect(screen.queryByRole("radiogroup", { name: "Linguagem da quest" })).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Iniciar plantão" }));
    await waitFor(() => expect(sentBody).toEqual({ scenario_id: "linear-unico", stack: "python" }));
  });

  it("exibe o rótulo da stack no cabeçalho da partida, busca o glossário com ?stack= e exibe a stack no resumo", async () => {
    const requestedScenarioUrls: string[] = [];
    server.use(
      http.get("/api/scenarios/:id", ({ request, params }) => {
        requestedScenarioUrls.push(request.url);
        return HttpResponse.json({
          id: params.id,
          title: "A Noite em que o Natal Quase Não Chegou",
          summary: "Resumo",
          difficulty: "medio",
          estimated_minutes: 30,
          tags: ["java"],
          stacks: [
            { id: "python", label: "Python · FastAPI" },
            { id: "java", label: "Java · Spring Boot" },
          ],
          characters: [{ id: "rafael", name: "Rafael", role: "CTO" }],
          glossary: [{ term: "HikariCP", definition: "Pool JDBC usado pelo Spring Boot." }],
          rounds: [{ id: "r01", order: 1, title: "Triagem" }],
        });
      }),
    );

    renderApp("/");
    const groups = await screen.findAllByRole("radiogroup", { name: "Linguagem da quest" });
    await userEvent.click(within(groups[0]!).getByRole("radio", { name: "Java · Spring Boot" }));
    await userEvent.click(screen.getAllByRole("button", { name: "Iniciar plantão" })[0]!);

    expect(await screen.findByRole("heading", { name: "Triagem" })).toBeInTheDocument();
    expect(screen.getByText(/Java · Spring Boot/)).toBeInTheDocument();

    await waitFor(() => {
      expect(requestedScenarioUrls.some((u) => u.includes("/api/scenarios/natal-2026?stack=java"))).toBe(true);
    });

    await userEvent.click(screen.getByRole("button", { name: /Glossário/ }));
    const dialog = await screen.findByRole("dialog", { name: "Glossário" });
    expect(within(dialog).getByText("HikariCP")).toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole("button", { name: "Fechar glossário" }));

    for (const title of ["Triagem", "Estancar o sangramento"]) {
      await screen.findByRole("heading", { name: title });
      for (const ta of screen.getAllByRole("textbox")) await userEvent.type(ta, "pool");
      await userEvent.click(screen.getByRole("button", { name: "Enviar respostas" }));
      await userEvent.click(await screen.findByRole("button", { name: /Próxima rodada|Ver resumo final/ }));
    }

    expect(await screen.findByText("Plantão encerrado")).toBeInTheDocument();
    expect(screen.getByText("Java · Spring Boot")).toBeInTheDocument();
  });
});

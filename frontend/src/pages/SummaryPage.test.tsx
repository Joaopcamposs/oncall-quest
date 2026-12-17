// Testes da tela de resumo (/summary): exibição do relatório final (LLM e regras).
import { screen, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { server } from "../mocks/server";
import { saveSession } from "../lib/storage";
import { renderApp } from "../test/render";
import type { Summary } from "../types";

function seedFinishedSession() {
  saveSession({ sessionId: "sess-relatorio", scenarioId: "natal-2026" });
  server.use(
    http.get("/api/sessions/:sid", () =>
      HttpResponse.json({
        scenario_id: "natal-2026",
        stack: "python",
        current_round_id: null,
        completed_round_ids: ["r01", "r02"],
        total_score: 16,
        total_max: 20,
      }),
    ),
  );
}

describe("SummaryPage relatório final", () => {
  it("mostra as seções do relatório LLM e omite seções vazias sem rodapé de regras", async () => {
    seedFinishedSession();
    const summaryPayload: Summary = {
      scenario_id: "natal-2026",
      rounds: [],
      total_score: 16,
      total_max: 20,
      grade: "A",
      report: {
        source: "llm",
        headline: "Você conduziu o plantão com boa técnica.",
        strengths: ["Identificou o pool esgotado."],
        gaps: [],
        conduct: ["Comunicou prazos com clareza."],
        study: ["Ajuste de pool_size e max_overflow."],
      },
    };
    server.use(http.get("/api/sessions/:sid/summary", () => HttpResponse.json(summaryPayload)));

    renderApp("/summary");

    const section = await screen.findByRole("region", { name: "Relatório do plantão" });
    expect(within(section).getByText("Você conduziu o plantão com boa técnica.")).toBeInTheDocument();
    expect(within(section).getByRole("heading", { name: "Pontos fortes" })).toBeInTheDocument();
    expect(within(section).getByText("Identificou o pool esgotado.")).toBeInTheDocument();
    expect(within(section).getByRole("heading", { name: "Conduta no incidente" })).toBeInTheDocument();
    expect(within(section).getByRole("heading", { name: "O que estudar" })).toBeInTheDocument();
    expect(within(section).queryByRole("heading", { name: "Lacunas" })).not.toBeInTheDocument();
    expect(within(section).queryByText("Relatório gerado sem LLM")).not.toBeInTheDocument();
  });

  it("mostra o rodapé discreto quando o relatório veio das regras", async () => {
    seedFinishedSession();
    const summaryPayload: Summary = {
      scenario_id: "natal-2026",
      rounds: [],
      total_score: 12,
      total_max: 20,
      grade: "B",
      report: {
        source: "rules",
        headline: "Você conteve o incidente, mas deixou lacunas importantes pelo caminho.",
        strengths: ["Identificou o pool esgotado"],
        gaps: ["Explicou a query lenta"],
        conduct: ["Evitou penalidade: Reiniciou o banco às cegas"],
        study: [],
      },
    };
    server.use(http.get("/api/sessions/:sid/summary", () => HttpResponse.json(summaryPayload)));

    renderApp("/summary");

    const section = await screen.findByRole("region", { name: "Relatório do plantão" });
    expect(within(section).getByRole("heading", { name: "Pontos fortes" })).toBeInTheDocument();
    expect(within(section).getByRole("heading", { name: "Lacunas" })).toBeInTheDocument();
    expect(within(section).getByRole("heading", { name: "Conduta no incidente" })).toBeInTheDocument();
    expect(within(section).queryByRole("heading", { name: "O que estudar" })).not.toBeInTheDocument();
    expect(within(section).getByText("Relatório gerado sem LLM")).toBeInTheDocument();
  });
});

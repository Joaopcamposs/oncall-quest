// Testes do histórico na Home, replay (/replay/:sessionId), treino por rodada e download da gravação.
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { server } from "../mocks/server";
import { loadHistory, loadSession, recordHistory, saveSession } from "../lib/storage";
import { renderApp } from "../test/render";
import type { SessionRecording } from "../types";

const sampleRecording: SessionRecording = {
  session_id: "rec-1",
  scenario_id: "natal-2026",
  stack: "python",
  created_at: "2026-12-27T13:57:56Z",
  practice_round_id: null,
  rounds: [
    {
      round_id: "r01",
      title: "Triagem",
      exact: true,
      steps: [
        {
          seq: 0,
          answered_at: "2026-12-27T13:58:14Z",
          seconds: 18,
          shown: [{ seq: 0, kind: "message", from: "rafael", text: "O que está acontecendo?" }],
          prompt: "Que erro tá derrubando a API?",
          answer: "esgotamento de pool",
          opened: [{ id: "config-cloudsql", title: "Cloud SQL (`db.yaml`)" }],
        },
      ],
      closing: [{ seq: 17, kind: "message", from: "rafael", text: "Boa, vamos atacar o pool." }],
      result: {
        round_id: "r01",
        score: 3,
        max: 3,
        grade: "S",
        criteria: [
          {
            id: "c-pool",
            label: "Identificou o pool",
            kind: "concept",
            points: 3,
            earned: 3,
            hit: true,
            partial: false,
            feedback: "Acertou.",
          },
        ],
        explanation: "## Explicação\n\nPool esgotado.",
        next_narrative: "Próximo capítulo.",
        next_round_id: "r02",
      },
    },
    {
      round_id: "r02",
      title: "Estancar o sangramento",
      exact: false,
      steps: [
        {
          seq: 0,
          answered_at: "2026-12-27T14:00:00Z",
          seconds: 75,
          shown: [{ seq: 0, kind: "message", from: "rafael", text: "Reverto a versão?" }],
          prompt: "O que você recomenda?",
          answer: "desligar a feature flag",
          opened: [],
        },
      ],
      closing: [],
      result: null,
    },
  ],
};

function stubRecordingAndSession(recording: SessionRecording, currentRoundId: string | null = null) {
  server.use(
    http.get("/api/sessions/:sid/recording", () => HttpResponse.json(recording)),
    http.get("/api/sessions/:sid", () =>
      HttpResponse.json({
        scenario_id: recording.scenario_id,
        stack: recording.stack,
        current_round_id: currentRoundId,
        completed_round_ids: recording.rounds.filter((r) => r.result).map((r) => r.round_id),
        total_score: 3,
        total_max: 3,
        practice_round_id: recording.practice_round_id,
      }),
    ),
  );
}

describe("Home e histórico de partidas", () => {
  it("omite a seção 'Minhas partidas' quando o histórico está vazio", async () => {
    renderApp("/");
    await screen.findByRole("heading", { name: "Cenários" });
    expect(screen.queryByRole("region", { name: "Minhas partidas" })).not.toBeInTheDocument();
  });

  it("migra sessão antiga ao abrir a home e mantém o histórico ao descartar", async () => {
    localStorage.setItem("oncall-quest:session", JSON.stringify({ sessionId: "legada-home", scenarioId: "natal-2026" }));
    server.use(
      http.get("/api/sessions/legada-home/recording", () =>
        HttpResponse.json({ ...sampleRecording, session_id: "legada-home", created_at: "2026-12-20T09:30:00Z" }),
      ),
    );
    renderApp("/");

    const section = await screen.findByRole("region", { name: "Minhas partidas" });
    expect(await within(section).findByText("A Noite em que o Natal Quase Não Chegou")).toBeInTheDocument();
    expect(within(section).getByRole("button", { name: "Rever" })).toBeInTheDocument();
    await waitFor(() => expect(loadHistory()[0]?.startedAt).toBe("2026-12-20T09:30:00Z"));

    await userEvent.click(screen.getByRole("button", { name: "Descartar" }));
    expect(loadSession()).toBeNull();
    expect(within(screen.getByRole("region", { name: "Minhas partidas" })).getByRole("button", { name: "Rever" })).toBeInTheDocument();
  });

  it("mantém a hora atual da migração quando buscar a gravação falha", async () => {
    localStorage.setItem("oncall-quest:session", JSON.stringify({ sessionId: "legada-sem-rec", scenarioId: "natal-2026" }));
    server.use(
      http.get("/api/sessions/legada-sem-rec/recording", () =>
        HttpResponse.json({ error: "Indisponível" }, { status: 500 }),
      ),
    );
    const before = Date.now();
    renderApp("/");

    await screen.findByRole("region", { name: "Minhas partidas" });
    const saved = loadHistory().find((e) => e.sessionId === "legada-sem-rec");
    expect(saved).toBeDefined();
    expect(new Date(saved!.startedAt).getTime()).toBeGreaterThanOrEqual(before - 1000);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("exibe treino da rodada e troca a partida em andamento sem apagar o histórico", async () => {
    saveSession({ sessionId: "antiga", scenarioId: "natal-2026", stack: "python" });
    recordHistory({
      sessionId: "antiga",
      scenarioId: "natal-2026",
      stack: "python",
      startedAt: "2026-12-27T13:57:56Z",
      practiceRoundId: "r02",
    });
    renderApp("/");

    const section = await screen.findByRole("region", { name: "Minhas partidas" });
    expect(within(section).getByText("treino da rodada 2")).toBeInTheDocument();
    expect(within(section).getByRole("button", { name: "Continuar" })).toBeInTheDocument();

    const startButtons = await screen.findAllByRole("button", { name: "Iniciar plantão" });
    await userEvent.click(startButtons[0]!);
    await screen.findByRole("heading", { name: "Triagem" });

    const newSid = loadSession()?.sessionId;
    expect(newSid).not.toBe("antiga");
    expect(loadHistory().map((h) => h.sessionId)).toEqual([newSid, "antiga"]);
  });
});

describe("ReplayPage", () => {
  it("mostra conversa, tempo, telas abertas, resultado sem rolar e aviso quando exact é false", async () => {
    stubRecordingAndSession(sampleRecording, null);
    renderApp("/replay/rec-1");

    expect(await screen.findByRole("heading", { name: "A Noite em que o Natal Quase Não Chegou" })).toBeInTheDocument();
    expect(screen.getByText("O que está acontecendo?")).toBeInTheDocument();
    expect(screen.getByText("esgotamento de pool")).toBeInTheDocument();
    expect(screen.getByText("18 s")).toBeInTheDocument();
    expect(screen.getByRole("list", { name: "Telas abertas antes desta resposta" })).toHaveTextContent("Cloud SQL");
    expect(screen.getByText("Boa, vamos atacar o pool.")).toBeInTheDocument();
    expect(screen.getByText("Identificou o pool")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Próxima rodada" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Continuar" })).not.toBeInTheDocument();
    expect(window.scrollTo).not.toHaveBeenCalled();

    // Segunda rodada começa recolhida e traz exact: false ao abrir.
    expect(screen.queryByText("desligar a feature flag")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Rodada 2: Estancar o sangramento/ }));
    expect(screen.getByRole("status")).toHaveTextContent(/remontadas com o roteiro atual/i);
    expect(screen.getByText("1 min 15 s")).toBeInTheDocument();
    expect(screen.getByText("desligar a feature flag")).toBeInTheDocument();
  });

  it("remove do histórico e volta para a home com aviso quando o servidor responde 404", async () => {
    recordHistory({
      sessionId: "perdida-1",
      scenarioId: "natal-2026",
      stack: "python",
      startedAt: "2026-12-27T13:57:56Z",
      practiceRoundId: null,
    });
    server.use(
      http.get("/api/sessions/:sid/recording", () => HttpResponse.json({ error: "Sessão não encontrada" }, { status: 404 })),
    );

    renderApp("/replay/perdida-1");

    expect(await screen.findByRole("heading", { name: "Plantão on-call" })).toBeInTheDocument();
    expect(await screen.findByText(/não existe mais no servidor/i)).toBeInTheDocument();
    expect(loadHistory()).toHaveLength(0);
    expect(screen.queryByRole("region", { name: "Minhas partidas" })).not.toBeInTheDocument();
  });

  it("permite continuar partida não terminada pelo replay", async () => {
    stubRecordingAndSession(sampleRecording, "r02");
    renderApp("/replay/rec-1");
    expect(await screen.findByRole("button", { name: "Continuar" })).toBeInTheDocument();
  });

  it("treina a rodada enviando round_id e stack, mostra aviso de treino em /play e no resumo", async () => {
    const sentBodies: unknown[] = [];
    server.use(
      http.get("/api/sessions/rec-1/recording", () => HttpResponse.json(sampleRecording)),
      http.get("/api/sessions/rec-1", () =>
        HttpResponse.json({
          scenario_id: "natal-2026",
          stack: "python",
          current_round_id: null,
          completed_round_ids: ["r01"],
          total_score: 3,
          total_max: 3,
          practice_round_id: null,
        }),
      ),
      http.post("/api/sessions", async ({ request }) => {
        sentBodies.push(await request.clone().json());
        return undefined;
      }),
    );

    renderApp("/replay/rec-1");
    await screen.findByRole("heading", { name: "A Noite em que o Natal Quase Não Chegou" });

    await userEvent.click(screen.getByRole("button", { name: /Rodada 2: Estancar o sangramento/ }));
    const trainButtons = screen.getAllByRole("button", { name: "Treinar esta rodada" });
    await userEvent.click(trainButtons[1]!);

    await waitFor(() =>
      expect(sentBodies[0]).toEqual({ scenario_id: "natal-2026", stack: "python", round_id: "r02" }),
    );
    expect(await screen.findByRole("heading", { name: "Estancar o sangramento" })).toBeInTheDocument();
    expect(screen.getByText(/Treino · Rodada 2/)).toBeInTheDocument();

    for (const ta of screen.getAllByRole("textbox")) await userEvent.type(ta, "pool");
    await userEvent.click(screen.getByRole("button", { name: "Enviar respostas" }));
    await userEvent.click(await screen.findByRole("button", { name: "Ver resumo final" }));

    expect(await screen.findByText("Treino encerrado")).toBeInTheDocument();
    expect(screen.getByText("Treino da rodada 2")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Rever partida" })).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Treinar de novo" }));
    await waitFor(() =>
      expect(sentBodies[1]).toEqual({ scenario_id: "natal-2026", stack: "python", round_id: "r02" }),
    );
  });

  it("baixa a gravação em JSON com a data no nome do arquivo", async () => {
    stubRecordingAndSession(sampleRecording, null);
    const createObjectURL = vi.fn((blob: Blob) => {
      void blob;
      return "blob:mock-url";
    });
    const revokeObjectURL = vi.fn((url: string) => {
      void url;
    });
    vi.stubGlobal("URL", Object.assign(URL, { createObjectURL, revokeObjectURL }));
    const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});

    renderApp("/replay/rec-1");
    await userEvent.click(await screen.findByRole("button", { name: "Baixar gravação" }));

    expect(createObjectURL).toHaveBeenCalledTimes(1);
    const blob = createObjectURL.mock.calls[0]![0];
    expect(blob.type).toBe("application/json");
    expect(clickSpy).toHaveBeenCalledTimes(1);
    const anchor = clickSpy.mock.contexts[0] as HTMLAnchorElement;
    expect(anchor.download).toBe("oncall-quest-2026-12-27.json");
    expect(revokeObjectURL).toHaveBeenCalledWith("blob:mock-url");

    clickSpy.mockRestore();
    vi.unstubAllGlobals();
  });
});

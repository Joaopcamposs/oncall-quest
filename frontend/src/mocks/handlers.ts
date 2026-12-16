// Handlers MSW que simulam a API (docs/CONTRACT.md) com o cenário de exemplo; usados em `pnpm dev:mock` e nos testes.
import { http, HttpResponse } from "msw";
import { mockRounds, mockScenario, mockScenarioList } from "./data";
import type { RoundResult } from "../types";

interface MockSession {
  scenario_id: string;
  current_round_id: string | null;
  completed: RoundResult[];
  opened: Set<string>;
}
const sessions = new Map<string, MockSession>();
let counter = 0;

/** Zera as sessões em memória entre testes. */
export function resetMockState() {
  sessions.clear();
  counter = 0;
}

/** Corretor de mentira: acerta por palavras-chave simples, só para exercitar a UI. */
function buildResult(round_id: string, answers: Record<string, string>, opened: Set<string>): RoundResult {
  const text = Object.values(answers).join(" ").toLowerCase();
  const hitPool = /pool|conex/.test(text);
  const hitEvidence = opened.has("stacktrace-sentry") || opened.has("runbook");
  const nextId = round_id === "r01" ? "r02" : null;
  const criteria: RoundResult["criteria"] = [
    {
      id: "c-pool", label: "Identificou esgotamento do pool de conexões", kind: "concept", points: 2,
      earned: hitPool ? 2 : 0, hit: hitPool,
      feedback: hitPool ? "Isso: o QueuePool está estourado." : "Releia o stacktrace: o erro menciona QueuePool.",
    },
    {
      id: "e-opened", label: "Abriu os artefatos-chave antes de concluir", kind: "evidence", points: 1,
      earned: hitEvidence ? 1 : 0, hit: hitEvidence,
      feedback: hitEvidence ? "Boa: investigou antes de concluir." : "Abra stacktrace e código antes de concluir.",
    },
    {
      id: "c-blame", label: "Culpou uma pessoa", kind: "penalty", points: -1,
      earned: /culpa|fulano/.test(text) ? -1 : 0, hit: /culpa|fulano/.test(text),
      feedback: "Post-mortems sem culpados geram times mais seguros.",
    },
  ];
  const score = Math.max(0, criteria.reduce((a, c) => a + c.earned, 0));
  const pct = score / 3;
  return {
    round_id, score, max: 3,
    grade: pct >= 0.9 ? "S" : pct >= 0.75 ? "A" : pct >= 0.55 ? "B" : "C",
    criteria,
    explanation: "## O que realmente estava acontecendo\n\n✅ O pool de **10+10 conexões por worker** multiplicado por pods e workers passa de `max_connections`.\n\n❌ CPU do banco baixa **engana**: falta conexão, não processamento.",
    next_narrative: nextId ? "O erro caiu para ~4%, **mas não zerou**. O backlog continua crescendo..." : null,
    next_round_id: nextId,
  };
}

/** Rotas simuladas da API sob /api. */
export const handlers = [
  http.get("/api/scenarios", () => HttpResponse.json(mockScenarioList)),
  http.get("/api/scenarios/:id", ({ params }) =>
    params.id === mockScenario.id ? HttpResponse.json(mockScenario) : HttpResponse.json({ error: "Cenário não encontrado" }, { status: 404 }),
  ),
  http.post("/api/sessions", async ({ request }) => {
    const { scenario_id } = (await request.json()) as { scenario_id: string };
    if (scenario_id !== mockScenario.id) return HttpResponse.json({ error: "Cenário não encontrado" }, { status: 404 });
    const session_id = `mock-${++counter}`;
    sessions.set(session_id, { scenario_id, current_round_id: "r01", completed: [], opened: new Set() });
    return HttpResponse.json({ session_id, current_round_id: "r01" }, { status: 201 });
  }),
  http.get("/api/sessions/:sid", ({ params }) => {
    const s = sessions.get(params.sid as string);
    if (!s) return HttpResponse.json({ error: "Sessão não encontrada" }, { status: 404 });
    return HttpResponse.json({
      scenario_id: s.scenario_id,
      current_round_id: s.current_round_id,
      completed_round_ids: s.completed.map((r) => r.round_id),
      total_score: s.completed.reduce((a, r) => a + r.score, 0),
      total_max: s.completed.reduce((a, r) => a + r.max, 0),
    });
  }),
  http.get("/api/sessions/:sid/rounds/:rid", ({ params }) => {
    const s = sessions.get(params.sid as string);
    const round = mockRounds[params.rid as string];
    if (!s) return HttpResponse.json({ error: "Sessão não encontrada" }, { status: 404 });
    if (!round) return HttpResponse.json({ error: "Rodada não encontrada" }, { status: 404 });
    return HttpResponse.json(round);
  }),
  http.post("/api/sessions/:sid/artifacts/:aid/open", ({ params }) => {
    const s = sessions.get(params.sid as string);
    if (!s) return HttpResponse.json({ error: "Sessão não encontrada" }, { status: 404 });
    s.opened.add(params.aid as string);
    return new HttpResponse(null, { status: 204 });
  }),
  http.post("/api/sessions/:sid/rounds/:rid/answers", async ({ params, request }) => {
    const s = sessions.get(params.sid as string);
    if (!s) return HttpResponse.json({ error: "Sessão não encontrada" }, { status: 404 });
    const rid = params.rid as string;
    if (s.completed.some((r) => r.round_id === rid)) return HttpResponse.json({ error: "Rodada já respondida" }, { status: 409 });
    const { answers } = (await request.json()) as { answers: Record<string, string> };
    const result = buildResult(rid, answers, s.opened);
    s.completed.push(result);
    s.current_round_id = result.next_round_id;
    return HttpResponse.json(result);
  }),
  http.get("/api/sessions/:sid/summary", ({ params }) => {
    const s = sessions.get(params.sid as string);
    if (!s) return HttpResponse.json({ error: "Sessão não encontrada" }, { status: 404 });
    const total_score = s.completed.reduce((a, r) => a + r.score, 0);
    const total_max = s.completed.reduce((a, r) => a + r.max, 0);
    const pct = total_max ? total_score / total_max : 0;
    return HttpResponse.json({
      scenario_id: s.scenario_id,
      rounds: s.completed,
      total_score, total_max,
      grade: pct >= 0.9 ? "S" : pct >= 0.75 ? "A" : pct >= 0.55 ? "B" : "C",
    });
  }),
];

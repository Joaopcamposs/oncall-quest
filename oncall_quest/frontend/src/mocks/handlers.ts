// Handlers MSW que simulam a API (docs/CONTRACT.md) com os cenários de exemplo; usados em `pnpm dev:mock` e nos testes.
import { http, HttpResponse } from "msw";
import { buildGraphOutcome, getGraphArtifact, mockGraphNodes, mockGraphProbe, mockRounds, mockScenarioList, mockScenarios } from "./data";
import type {
  LlmKeyStatus,
  PublicAction,
  PublicProbe,
  RecordingArtifact,
  RecordingRound,
  RecordingStep,
  RoundResult,
  SessionRecording,
  TranscriptEntry,
  TurnRequest,
  TurnState,
  TurnTimer,
} from "../types";

interface MockGraphState {
  node_id: string;
  clock: string;
  visited: Set<string>;
  revealed: string[];
  transcript: TranscriptEntry[];
  replies: string[];
  pendingProbes: PublicProbe[];
  result: RoundResult | null;
}

interface MockSession {
  session_id: string;
  scenario_id: string;
  stack: string;
  created_at: string;
  practice_round_id: string | null;
  player_name: string | null;
  current_round_id: string | null;
  completed: RoundResult[];
  opened: Set<string>;
  openedUnreported: RecordingArtifact[];
  lastEventAt: number;
  recordedRounds: Map<string, RecordingRound>;
  graph?: MockGraphState;
  llmKey?: LlmKeyStatus;
}
const sessions = new Map<string, MockSession>();
let counter = 0;

/** Zera as sessões em memória entre testes. */
export function resetMockState() {
  sessions.clear();
  counter = 0;
}

function initGraphState(): MockGraphState {
  const start = mockGraphNodes["n-alerta"]!;
  const transcript: TranscriptEntry[] = start.messages.map((m, seq) => ({
    seq,
    kind: "message",
    from: m.from,
    text: m.text,
  }));
  return {
    node_id: start.id,
    clock: start.clock ?? "21h07",
    visited: new Set([start.id]),
    revealed: [...(start.reveal ?? [])],
    transcript,
    replies: [],
    pendingProbes: [],
    result: null,
  };
}

const DURATION_WORDS: Record<string, number> = {
  um: 1, uma: 1, dois: 2, duas: 2, tres: 3, quatro: 4, cinco: 5,
  dez: 10, quinze: 15, vinte: 20, trinta: 30, meio: 0.5, meia: 0.5,
};
const DURATION_UNITS: Record<string, number> = {
  s: 1, seg: 1, segundo: 1, segundos: 1,
  min: 60, minuto: 60, minutos: 60, minutinho: 60, minutinhos: 60,
  h: 3600, hora: 3600, horas: 3600,
};
const DURATION_RE = /\b(?:(\d+)\s*|(um|uma|dois|duas|tres|quatro|cinco|dez|quinze|vinte|trinta|meio|meia)\s+)(segundos?|seg|s|minutinhos?|minutos?|min|horas?|h)\b/;

function parseDurationSeconds(text: string): number | null {
  const normalized = text.normalize("NFKD").replace(/\p{Diacritic}/gu, "").toLowerCase().replace(/\s+/g, " ").trim();
  const m = DURATION_RE.exec(normalized);
  if (!m) return null;
  const amount = m[1] ? Number(m[1]) : (DURATION_WORDS[m[2]!] ?? 0);
  const mult = DURATION_UNITS[m[3]!] ?? 0;
  const seconds = Math.round(amount * mult);
  return Math.max(30, Math.min(600, seconds));
}

function matchesAlternative(pattern: string, normalized: string): boolean {
  if (pattern.length >= 2 && pattern.startsWith("/") && pattern.endsWith("/")) {
    return new RegExp(pattern.slice(1, -1)).test(normalized);
  }
  return normalized.includes(pattern);
}

function toTurnState(g: MockGraphState, timer: TurnTimer | null = null): TurnState {
  const node = mockGraphNodes[g.node_id]!;
  const probe = g.pendingProbes[0] ?? null;
  const actions: PublicAction[] = probe
    ? []
    : node.actions.map((a) => ({
        id: a.id,
        kind: a.kind,
        label: a.label,
        prompt: a.prompt,
        max_chars: a.max_chars,
      }));
  const artifacts = g.revealed.flatMap((id) => {
    const a = getGraphArtifact(id);
    return a ? [a] : [];
  });
  return {
    node_id: g.node_id,
    clock: g.clock,
    transcript: g.transcript,
    artifacts,
    actions,
    probe,
    timer,
    result: g.result,
  };
}

function artifactTitleFor(roundId: string, aid: string): string {
  const fromGraph = getGraphArtifact(aid);
  if (fromGraph) return fromGraph.title;
  const round = mockRounds[roundId];
  return round?.artifacts.find((a) => a.id === aid)?.title ?? aid;
}

function getOrCreateRecordingRound(s: MockSession, roundId: string): RecordingRound {
  let rec = s.recordedRounds.get(roundId);
  if (!rec) {
    rec = {
      round_id: roundId,
      title: mockRounds[roundId]?.title ?? roundId,
      exact: true,
      steps: [],
      closing: [],
      result: null,
    };
    s.recordedRounds.set(roundId, rec);
  }
  return rec;
}

/** Corretor de mentira: acerta por palavras-chave simples, só para exercitar a UI. */
function buildResult(round_id: string, answers: Record<string, string>, opened: Set<string>, isPractice = false): RoundResult {
  const text = Object.values(answers).join(" ").toLowerCase();
  const hitPool = /pool|conex/.test(text);
  const hitEvidence = opened.has("stacktrace-sentry") || opened.has("runbook");
  const nextId = isPractice ? null : (round_id === "r01" ? "r02" : null);
  const criteria: RoundResult["criteria"] = [
    {
      id: "c-pool", label: "Identificou esgotamento do pool de conexões", kind: "concept", points: 2,
      earned: hitPool ? 2 : 0, hit: hitPool, partial: false,
      feedback: hitPool ? "Isso: o QueuePool está estourado." : "Releia o stacktrace: o erro menciona QueuePool.",
    },
    {
      id: "e-opened", label: "Abriu os artefatos-chave antes de concluir", kind: "evidence", points: 1,
      earned: hitEvidence ? 1 : 0, hit: hitEvidence, partial: false,
      feedback: hitEvidence ? "Boa: investigou antes de concluir." : "Abra stacktrace e código antes de concluir.",
    },
    {
      id: "c-blame", label: "Culpou uma pessoa", kind: "penalty", points: -1,
      earned: /culpa|fulano/.test(text) ? -1 : 0, hit: /culpa|fulano/.test(text), partial: false,
      feedback: "Post-mortems sem culpados geram times mais seguros.",
    },
  ];
  const score = Math.max(0, criteria.reduce((a, c) => a + c.earned, 0));
  const pct = score / 3;
  return {
    round_id, score, max: 3,
    grade: pct >= 0.9 ? "S" : pct >= 0.75 ? "A" : pct >= 0.55 ? "B" : "C",
    ending: null,
    criteria,
    explanation: "## O que realmente estava acontecendo\n\n✅ O pool de **10+10 conexões por worker** multiplicado por pods e workers passa de `max_connections`.\n\n❌ CPU do banco baixa **engana**: falta conexão, não processamento.",
    next_narrative: nextId ? "O erro caiu para ~4%, **mas não zerou**. O backlog continua crescendo..." : null,
    next_round_id: nextId,
  };
}

function normalizePlayerName(raw: unknown): { ok: true; value: string | null } | { ok: false } {
  if (raw === undefined || raw === null) return { ok: true, value: null };
  if (typeof raw !== "string") return { ok: false };
  const hasControl = [...raw].some((ch) => {
    const code = ch.charCodeAt(0);
    return code < 32 || code === 127;
  });
  if (hasControl) return { ok: false };
  const collapsed = raw.trim().replace(/\s+/g, " ");
  if (collapsed.length > 40) return { ok: false };
  return { ok: true, value: collapsed || null };
}

/** Rotas simuladas da API sob /api. */
export const handlers = [
  http.get("/api/config", () => HttpResponse.json({ llm_available: true, default_judge: false })),
  http.get("/api/scenarios", () => HttpResponse.json(mockScenarioList)),
  http.get("/api/scenarios/:id", ({ params, request }) => {
    const scenario = mockScenarios[params.id as string];
    if (!scenario) return HttpResponse.json({ error: "Cenário não encontrado" }, { status: 404 });
    const stack = new URL(request.url).searchParams.get("stack");
    if (stack && !scenario.stacks.some((st) => st.id === stack)) {
      return HttpResponse.json(
        { error: "Stack inválida", details: [{ field: "query.stack", message: "stack inválida" }] },
        { status: 422 },
      );
    }
    if (stack === "java") {
      return HttpResponse.json({
        ...scenario,
        glossary: [
          ...scenario.glossary,
          { term: "HikariCP", definition: "Pool de conexões JDBC padrão do Spring Boot." },
        ],
      });
    }
    return HttpResponse.json(scenario);
  }),
  http.post("/api/sessions", async ({ request }) => {
    const { scenario_id, stack, round_id, player_name } = (await request.json()) as {
      scenario_id: string;
      stack?: string;
      round_id?: string | null;
      player_name?: string | null;
    };
    const scenario = mockScenarios[scenario_id];
    if (!scenario) return HttpResponse.json({ error: "Cenário não encontrado" }, { status: 404 });
    const resolvedStack = stack ?? scenario.stacks[0]!.id;
    if (!scenario.stacks.some((st) => st.id === resolvedStack)) {
      return HttpResponse.json(
        { error: "Stack inválida", details: [{ field: "body.stack", message: "stack inválida" }] },
        { status: 422 },
      );
    }
    const practiceRoundId = round_id ?? null;
    if (practiceRoundId !== null && !scenario.rounds.some((r) => r.id === practiceRoundId)) {
      return HttpResponse.json(
        { error: "Rodada inválida", details: [{ field: "body.round_id", message: "rodada inválida" }] },
        { status: 422 },
      );
    }
    const parsedName = normalizePlayerName(player_name);
    if (!parsedName.ok) {
      return HttpResponse.json(
        { error: "Nome do jogador inválido.", details: [{ field: "body.player_name", message: "nome inválido" }] },
        { status: 422 },
      );
    }
    const session_id = `mock-${++counter}`;
    const firstRoundId = practiceRoundId ?? scenario.rounds[0]!.id;
    const isGraph = mockRounds[firstRoundId]?.mode === "graph";
    sessions.set(session_id, {
      session_id,
      scenario_id,
      stack: resolvedStack,
      created_at: new Date().toISOString(),
      practice_round_id: practiceRoundId,
      player_name: parsedName.value,
      current_round_id: firstRoundId,
      completed: [],
      opened: new Set(),
      openedUnreported: [],
      lastEventAt: Date.now(),
      recordedRounds: new Map(),
      graph: isGraph ? initGraphState() : undefined,
    });
    return HttpResponse.json({ session_id, current_round_id: firstRoundId }, { status: 201 });
  }),
  http.get("/api/sessions/:sid", ({ params }) => {
    const s = sessions.get(params.sid as string);
    if (!s) return HttpResponse.json({ error: "Sessão não encontrada" }, { status: 404 });
    return HttpResponse.json({
      scenario_id: s.scenario_id,
      stack: s.stack,
      current_round_id: s.current_round_id,
      completed_round_ids: s.completed.map((r) => r.round_id),
      total_score: s.completed.reduce((a, r) => a + r.score, 0),
      total_max: s.completed.reduce((a, r) => a + r.max, 0),
      practice_round_id: s.practice_round_id,
      player_name: s.player_name,
    });
  }),
  http.delete("/api/sessions/:sid", ({ params }) => {
    const sid = params.sid as string;
    if (!sessions.delete(sid)) {
      return HttpResponse.json({ error: "Sessão não encontrada" }, { status: 404 });
    }
    return new HttpResponse(null, { status: 204 });
  }),
  http.get("/api/sessions/:sid/recording", ({ params }) => {
    const s = sessions.get(params.sid as string);
    if (!s) return HttpResponse.json({ error: "Sessão não encontrada" }, { status: 404 });
    const scenario = mockScenarios[s.scenario_id];
    const order = scenario ? scenario.rounds.map((r) => r.id) : [...s.recordedRounds.keys()];
    const rounds = order
      .map((id) => s.recordedRounds.get(id))
      .filter((r): r is RecordingRound => r !== undefined && r.steps.length > 0);
    const payload: SessionRecording = {
      session_id: s.session_id,
      scenario_id: s.scenario_id,
      stack: s.stack,
      created_at: s.created_at,
      practice_round_id: s.practice_round_id,
      player_name: s.player_name,
      rounds,
    };
    return HttpResponse.json(payload);
  }),
  http.get("/api/sessions/:sid/llm-key", ({ params }) => {
    const s = sessions.get(params.sid as string);
    if (!s) return HttpResponse.json({ error: "Sessão não encontrada" }, { status: 404 });
    return HttpResponse.json(s.llmKey ?? { enabled: false, masked: null, expires_at: null });
  }),
  http.post("/api/sessions/:sid/llm-key", async ({ params, request }) => {
    const s = sessions.get(params.sid as string);
    if (!s) return HttpResponse.json({ error: "Sessão não encontrada" }, { status: 404 });
    const { api_key } = (await request.json()) as { api_key?: string };
    const trimmed = (api_key ?? "").trim();
    if (!trimmed) {
      return HttpResponse.json(
        { error: "Chave inválida", details: [{ field: "body.api_key", message: "chave inválida" }] },
        { status: 422 },
      );
    }
    const masked = trimmed.length >= 7 ? `${trimmed.slice(0, 4)}…${trimmed.slice(-3)}` : "****";
    const status: LlmKeyStatus = {
      enabled: true,
      masked,
      expires_at: new Date(Date.now() + 7200_000).toISOString(),
    };
    s.llmKey = status;
    return HttpResponse.json(status);
  }),
  http.delete("/api/sessions/:sid/llm-key", ({ params }) => {
    const s = sessions.get(params.sid as string);
    if (!s) return HttpResponse.json({ error: "Sessão não encontrada" }, { status: 404 });
    s.llmKey = undefined;
    return new HttpResponse(null, { status: 204 });
  }),
  http.get("/api/sessions/:sid/rounds/:rid", ({ params }) => {
    const s = sessions.get(params.sid as string);
    const round = mockRounds[params.rid as string];
    if (!s) return HttpResponse.json({ error: "Sessão não encontrada" }, { status: 404 });
    if (!round) return HttpResponse.json({ error: "Rodada não encontrada" }, { status: 404 });
    if (round.mode === "graph" && s.graph) {
      return HttpResponse.json({
        ...round,
        artifacts: s.graph.revealed.flatMap((id) => {
          const a = getGraphArtifact(id);
          return a ? [a] : [];
        }),
      });
    }
    return HttpResponse.json(round);
  }),
  http.get("/api/sessions/:sid/rounds/:rid/turn", ({ params }) => {
    const s = sessions.get(params.sid as string);
    const round = mockRounds[params.rid as string];
    if (!s) return HttpResponse.json({ error: "Sessão não encontrada" }, { status: 404 });
    if (!round) return HttpResponse.json({ error: "Rodada não encontrada" }, { status: 404 });
    if (round.mode !== "graph" || !s.graph) return HttpResponse.json({ error: "Rodada não usa turnos" }, { status: 409 });
    return HttpResponse.json(toTurnState(s.graph));
  }),
  http.post("/api/sessions/:sid/rounds/:rid/turns", async ({ params, request }) => {
    const s = sessions.get(params.sid as string);
    const rid = params.rid as string;
    const round = mockRounds[rid];
    if (!s) return HttpResponse.json({ error: "Sessão não encontrada" }, { status: 404 });
    if (!round) return HttpResponse.json({ error: "Rodada não encontrada" }, { status: 404 });
    if (round.mode !== "graph" || !s.graph) return HttpResponse.json({ error: "Rodada não usa turnos" }, { status: 409 });
    if (s.completed.some((r) => r.round_id === rid)) return HttpResponse.json({ error: "Rodada já concluída" }, { status: 409 });

    const body = (await request.json()) as TurnRequest;
    const prevTranscriptLen = s.graph.transcript.length;
    const recRound = getOrCreateRecordingRound(s, rid);
    const now = Date.now();
    const elapsedSeconds = Math.max(0, Math.round((now - s.lastEventAt) / 1000));
    if (s.graph.pendingProbes.length > 0) {
      if (body.action_id !== "probe") {
        return HttpResponse.json({ error: "Ação indisponível neste momento." }, { status: 422 });
      }
      const text = (body.text ?? "").trim();
      if (!text) return HttpResponse.json({ error: "Resposta vazia" }, { status: 422 });
      if (text.length > 800) return HttpResponse.json({ error: "Resposta acima do limite" }, { status: 422 });

      const probeQuestion = s.graph.pendingProbes[0]!.question;
      s.graph.transcript.push({ seq: s.graph.transcript.length, kind: "player", from: "player", text });
      s.graph.replies.push(text);
      s.graph.pendingProbes.shift();

      const step: RecordingStep = {
        seq: recRound.steps.length,
        answered_at: new Date(now).toISOString(),
        seconds: elapsedSeconds,
        shown: prevTranscriptLen > 0 ? s.graph.transcript.slice(prevTranscriptLen - 1, prevTranscriptLen) : [],
        prompt: probeQuestion,
        answer: text,
        opened: s.openedUnreported.splice(0),
      };
      recRound.steps.push(step);
      s.lastEventAt = now;

      if (s.graph.pendingProbes.length > 0) {
        s.graph.transcript.push({
          seq: s.graph.transcript.length,
          kind: "message",
          from: "rafael",
          text: s.graph.pendingProbes[0]!.question,
        });
      } else {
        const dest = mockGraphNodes[s.graph.node_id]!;
        const closingStart = s.graph.transcript.length;
        for (const m of dest.messages) {
          s.graph.transcript.push({ seq: s.graph.transcript.length, kind: "message", from: m.from, text: m.text });
        }
        const hitPool = s.graph.replies.some((r) => /pool|conex/i.test(r));
        const result = buildGraphOutcome(dest.ending!, s.opened, hitPool);
        s.graph.result = result;
        s.completed.push(result);
        s.current_round_id = result.next_round_id;
        recRound.closing = s.graph.transcript.slice(closingStart);
        recRound.result = result;
      }
      return HttpResponse.json(toTurnState(s.graph));
    }

    const node = mockGraphNodes[s.graph.node_id]!;
    const action = node.actions.find((a) => a.id === body.action_id);
    if (!action) return HttpResponse.json({ error: "Ação indisponível no nó atual" }, { status: 422 });

    let nextNodeId: string;
    let playerText: string;
    let playerKind: TranscriptEntry["kind"] = "action";

    if (action.kind === "investigate") {
      playerText = `Você: ${action.label}`;
      nextNodeId = action.goto ?? s.graph.node_id;
      for (const aid of action.reveal ?? []) {
        if (!s.graph.revealed.includes(aid)) s.graph.revealed.push(aid);
      }
    } else if (action.kind === "choice") {
      playerKind = "player";
      playerText = action.say ?? action.label;
      nextNodeId = action.goto ?? s.graph.node_id;
    } else {
      const text = (body.text ?? "").trim();
      if (!text) return HttpResponse.json({ error: "Resposta vazia" }, { status: 422 });
      if (action.max_chars && text.length > action.max_chars) {
        return HttpResponse.json({ error: "Resposta acima do limite" }, { status: 422 });
      }
      playerKind = "player";
      playerText = text;
      const normalized = text.normalize("NFKD").replace(/\p{Diacritic}/gu, "").toLowerCase();
      const matched = (action.routes ?? []).find((r) => {
        const textOk = !r.match || r.match.some((m) => matchesAlternative(m, normalized));
        const openedOk = !r.requires_opened || r.requires_opened.every((id) => s.opened.has(id));
        return textOk && openedOk;
      });
      nextNodeId = matched?.goto ?? s.graph.node_id;
    }

    const shownBefore = recRound.steps.length === 0
      ? s.graph.transcript.slice(0, prevTranscriptLen)
      : s.graph.transcript.slice(Math.max(0, prevTranscriptLen - 1), prevTranscriptLen).filter((e) => e.kind === "message");

    const step: RecordingStep = {
      seq: recRound.steps.length,
      answered_at: new Date(now).toISOString(),
      seconds: elapsedSeconds,
      shown: shownBefore,
      prompt: action.prompt ?? action.label,
      answer: playerText,
      opened: s.openedUnreported.splice(0),
    };
    recRound.steps.push(step);
    s.lastEventAt = now;

    s.graph.transcript.push({ seq: s.graph.transcript.length, kind: playerKind, from: "player", text: playerText });
    if (action.kind === "reply") s.graph.replies.push(playerText);

    const dest = mockGraphNodes[nextNodeId]!;
    const stayedInPlace = action.kind === "investigate" && !action.goto;
    const hitPool = s.graph.replies.some((r) => /pool|conex/i.test(r));
    const triggerProbe = !stayedInPlace && dest.ending && dest.ending !== "bad" && !hitPool;
    const afterPlayerLen = s.graph.transcript.length;

    let timer: TurnTimer | null = null;
    if (!stayedInPlace) {
      const alreadyVisited = s.graph.visited.has(nextNodeId);
      if (!triggerProbe) {
        const msgs = alreadyVisited ? (dest.revisit_messages ?? []) : dest.messages;
        for (const m of msgs) {
          s.graph.transcript.push({ seq: s.graph.transcript.length, kind: "message", from: m.from, text: m.text });
        }
      }
      s.graph.visited.add(nextNodeId);
      for (const aid of dest.reveal ?? []) {
        if (!s.graph.revealed.includes(aid)) s.graph.revealed.push(aid);
      }
      if (dest.clock) s.graph.clock = dest.clock;
      s.graph.node_id = nextNodeId;
      if (dest.timer_seconds !== undefined && !dest.ending) {
        timer = {
          seconds: parseDurationSeconds(playerText) ?? dest.timer_seconds,
          nudge: dest.timer_nudge ?? "E aí, alguma novidade?",
        };
      }
    }

    if (triggerProbe) {
      s.graph.pendingProbes = [mockGraphProbe];
      s.graph.transcript.push({
        seq: s.graph.transcript.length,
        kind: "message",
        from: "rafael",
        text: mockGraphProbe.question,
      });
    } else if (dest.ending) {
      const result = buildGraphOutcome(dest.ending, s.opened, dest.ending === "bad" ? false : hitPool);
      s.graph.result = result;
      s.completed.push(result);
      s.current_round_id = result.next_round_id;
      recRound.closing = s.graph.transcript.slice(afterPlayerLen);
      recRound.result = result;
    }

    return HttpResponse.json(toTurnState(s.graph, timer));
  }),
  http.post("/api/sessions/:sid/artifacts/:aid/open", ({ params }) => {
    const s = sessions.get(params.sid as string);
    if (!s) return HttpResponse.json({ error: "Sessão não encontrada" }, { status: 404 });
    const aid = params.aid as string;
    if (s.graph && !s.graph.revealed.includes(aid)) {
      return HttpResponse.json({ error: "Artefato não encontrado" }, { status: 404 });
    }
    if (!s.opened.has(aid)) {
      s.opened.add(aid);
      const rid = s.current_round_id ?? "";
      s.openedUnreported.push({ id: aid, title: artifactTitleFor(rid, aid) });
    }
    return new HttpResponse(null, { status: 204 });
  }),
  http.post("/api/sessions/:sid/rounds/:rid/answers", async ({ params, request }) => {
    const s = sessions.get(params.sid as string);
    if (!s) return HttpResponse.json({ error: "Sessão não encontrada" }, { status: 404 });
    const rid = params.rid as string;
    if (mockRounds[rid]?.mode === "graph") return HttpResponse.json({ error: "Rodada usa turnos" }, { status: 409 });
    if (s.completed.some((r) => r.round_id === rid)) return HttpResponse.json({ error: "Rodada já respondida" }, { status: 409 });
    const { answers } = (await request.json()) as { answers: Record<string, string> };
    const result = buildResult(rid, answers, s.opened, s.practice_round_id !== null);
    s.completed.push(result);
    s.current_round_id = result.next_round_id;
    const round = mockRounds[rid];
    const now = Date.now();
    const elapsedSeconds = Math.max(0, Math.round((now - s.lastEventAt) / 1000));
    const recRound = getOrCreateRecordingRound(s, rid);
    const openedSnapshot = s.openedUnreported.splice(0);
    if (round) {
      round.questions.forEach((q, idx) => {
        recRound.steps.push({
          seq: idx,
          answered_at: new Date(now).toISOString(),
          seconds: idx === 0 ? elapsedSeconds : 0,
          shown: idx === 0 ? [{ seq: 0, kind: "message", from: "narrador", text: round.narrative }] : [],
          prompt: q.prompt,
          answer: answers[q.id] ?? "",
          opened: idx === 0 ? openedSnapshot : [],
        });
      });
    }
    recRound.result = result;
    s.lastEventAt = now;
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
      report: s.current_round_id === null
        ? {
          source: "rules",
          headline: "Plantão simulado concluído.",
          strengths: ["Investigação inicial concluída"],
          gaps: [],
          conduct: [],
          study: [],
        }
        : null,
    });
  }),
];

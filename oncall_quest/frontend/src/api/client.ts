// Cliente tipado da API (prefixo /api). Erros viram ApiError com a mensagem do campo `error`.
import type {
  AppConfig,
  CreateSessionRequest,
  LlmKeyStatus,
  Round,
  RoundResult,
  ScenarioDetail,
  ScenarioListItem,
  SessionCreated,
  SessionRecording,
  SessionState,
  Summary,
  TurnRequest,
  TurnState,
} from "../types";

/** Erro HTTP da API; `status` 0 significa falha de rede. */
export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...init?.headers },
    });
  } catch {
    throw new ApiError(0, "Não foi possível falar com o servidor. Verifique sua conexão.");
  }
  if (!res.ok) {
    let message = `Erro ${res.status}`;
    try {
      const body = (await res.json()) as { error?: unknown };
      if (typeof body.error === "string") message = body.error;
    } catch {
      /* corpo não-JSON */
    }
    throw new ApiError(res.status, message);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

/** Um 404 numa rota de sessão significa partida perdida (CONTRACT.md): o cliente limpa a sessão e oferece recomeçar. */
export function isSessionGone(error: unknown): boolean {
  return error instanceof ApiError && error.status === 404;
}

/** Chamadas da API, uma por rota do contrato. */
export const api = {
  getConfig: () => request<AppConfig>("/config"),
  listScenarios: () => request<ScenarioListItem[]>("/scenarios"),
  getScenario: (id: string, stack?: string) =>
    request<ScenarioDetail>(stack ? `/scenarios/${id}?stack=${encodeURIComponent(stack)}` : `/scenarios/${id}`),
  createSession: (payload: CreateSessionRequest) => {
    const body: { scenario_id: string; stack?: string; round_id?: string; player_name?: string } = {
      scenario_id: payload.scenario_id,
    };
    if (payload.stack) body.stack = payload.stack;
    if (payload.round_id) body.round_id = payload.round_id;
    const trimmedName = payload.player_name?.trim();
    if (trimmedName) body.player_name = trimmedName;
    return request<SessionCreated>("/sessions", {
      method: "POST",
      body: JSON.stringify(body),
    });
  },
  getSession: (sid: string) => request<SessionState>(`/sessions/${sid}`),
  deleteSession: (sid: string) => request<void>(`/sessions/${sid}`, { method: "DELETE" }),
  getRecording: (sid: string) => request<SessionRecording>(`/sessions/${sid}/recording`),
  getLlmKeyStatus: (sid: string) => request<LlmKeyStatus>(`/sessions/${sid}/llm-key`),
  setLlmKey: (sid: string, api_key: string) =>
    request<LlmKeyStatus>(`/sessions/${sid}/llm-key`, {
      method: "POST",
      body: JSON.stringify({ api_key }),
    }),
  deleteLlmKey: (sid: string) =>
    request<void>(`/sessions/${sid}/llm-key`, { method: "DELETE" }),
  getRound: (sid: string, rid: string) => request<Round>(`/sessions/${sid}/rounds/${rid}`),
  openArtifact: (sid: string, aid: string) =>
    request<void>(`/sessions/${sid}/artifacts/${aid}/open`, { method: "POST" }),
  submitAnswers: (sid: string, rid: string, answers: Record<string, string>) =>
    request<RoundResult>(`/sessions/${sid}/rounds/${rid}/answers`, {
      method: "POST",
      body: JSON.stringify({ answers }),
    }),
  getTurn: (sid: string, rid: string) => request<TurnState>(`/sessions/${sid}/rounds/${rid}/turn`),
  takeTurn: (sid: string, rid: string, body: TurnRequest) =>
    request<TurnState>(`/sessions/${sid}/rounds/${rid}/turns`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  getSummary: (sid: string) => request<Summary>(`/sessions/${sid}/summary`),
};

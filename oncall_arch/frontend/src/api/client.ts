// Cliente HTTP tipado da API do módulo (`/arch/api`).
import type {
  QuoteResponse,
  RehearsalResponse,
  ScenarioSummary,
  SessionState,
  SubmitRoundResponse,
} from "../types";

const BASE = `${import.meta.env.BASE_URL}api`;

/** Erro vindo da API com mensagem legível em português. */
export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...init?.headers,
    },
  });
  if (!response.ok) {
    let message = "Não foi possível completar a operação.";
    try {
      const body = (await response.json()) as { error?: string };
      if (typeof body.error === "string") message = body.error;
    } catch {
      // Mantém mensagem padrão se resposta não for JSON.
    }
    throw new ApiError(response.status, message);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

/** Lista pública dos cenários disponíveis. */
export function fetchScenarios(): Promise<ScenarioSummary[]> {
  return request<ScenarioSummary[]>("/scenarios");
}

/** Cria uma nova partida para o cenário escolhido. */
export function createSession(scenarioId: string): Promise<{ session_id: string }> {
  return request<{ session_id: string }>("/sessions", {
    method: "POST",
    body: JSON.stringify({ scenario_id: scenarioId }),
  });
}

/** Carrega o estado atual da partida. */
export function fetchSession(sessionId: string): Promise<SessionState> {
  return request<SessionState>(`/sessions/${encodeURIComponent(sessionId)}`);
}

/** Simula custo e esforço sem devolver latência nem disponibilidade. */
export function fetchQuote(
  sessionId: string,
  choices: Record<string, string>,
): Promise<QuoteResponse> {
  return request<QuoteResponse>(`/sessions/${encodeURIComponent(sessionId)}/quote`, {
    method: "POST",
    body: JSON.stringify({ choices }),
  });
}

/** Executa o único ensaio permitido na rodada atual (sem nota nem veredito). */
export function rehearseRound(
  sessionId: string,
  roundNumber: number,
  choices: Record<string, string>,
): Promise<RehearsalResponse> {
  return request<RehearsalResponse>(
    `/sessions/${encodeURIComponent(sessionId)}/rounds/${roundNumber}/rehearsal`,
    {
      method: "POST",
      body: JSON.stringify({ choices }),
    },
  );
}

/** Apaga a partida e todas as linhas dependentes. */
export function deleteSession(sessionId: string): Promise<void> {
  return request<void>(`/sessions/${encodeURIComponent(sessionId)}`, {
    method: "DELETE",
  });
}

/** Submete as escolhas da rodada atual e devolve resultado + trade-off. */
export function submitRound(
  sessionId: string,
  roundNumber: number,
  choices: Record<string, string>,
): Promise<SubmitRoundResponse> {
  return request<SubmitRoundResponse>(
    `/sessions/${encodeURIComponent(sessionId)}/rounds/${roundNumber}`,
    {
      method: "POST",
      body: JSON.stringify({ choices }),
    },
  );
}

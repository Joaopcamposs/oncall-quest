// Cliente HTTP fino para `/review/api/*`.
import type {
  CategoriesPayload,
  DraftState,
  ReviewResult,
  ScenarioSummary,
  SessionDetail,
} from "../types";
import { strings } from "../strings";

const BASE = `${import.meta.env.BASE_URL}api`;

/** Erro retornado pela API já com mensagem em português. */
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
    let message: string = strings.errorGeneric;
    try {
      const body = (await response.json()) as { error?: string };
      if (body.error) message = body.error;
    } catch {
      // Usa mensagem padrão se a resposta não for JSON.
    }
    throw new ApiError(response.status, message);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

/** Lista pública dos pull requests disponíveis. */
export function fetchScenarios(): Promise<ScenarioSummary[]> {
  return request<ScenarioSummary[]>("/scenarios");
}

/** Categorias fixas e regras públicas da nota. */
export function fetchCategories(): Promise<CategoriesPayload> {
  return request<CategoriesPayload>("/categories");
}

/** Abre uma nova partida para o PR selecionado. */
export function createSession(scenarioId: string): Promise<{ session_id: string }> {
  return request<{ session_id: string }>("/sessions", {
    method: "POST",
    body: JSON.stringify({ scenario_id: scenarioId }),
  });
}

/** Busca o PR e o resultado (quando já enviado). */
export function fetchSession(sessionId: string): Promise<SessionDetail> {
  return request<SessionDetail>(`/sessions/${encodeURIComponent(sessionId)}`);
}

/** Envia a revisão final (envio único por partida). */
export function submitReview(sessionId: string, draft: DraftState): Promise<ReviewResult> {
  return request<ReviewResult>(`/sessions/${encodeURIComponent(sessionId)}/review`, {
    method: "POST",
    body: JSON.stringify(draft),
  });
}

/** Apaga a partida no servidor (responde 204 ou 404). */
export function deleteSession(sessionId: string): Promise<void> {
  return request<void>(`/sessions/${encodeURIComponent(sessionId)}`, {
    method: "DELETE",
  });
}

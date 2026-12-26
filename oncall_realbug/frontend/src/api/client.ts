// Chamadas à API do módulo e os formatos que ela devolve (docs/DESIGN.md).

export type Difficulty = "media" | "dificil";

export interface MissionSummary {
  id: string;
  title: string;
  summary: string;
  difficulty: Difficulty;
  minutes: [number, number];
}

export interface MissionDetail extends MissionSummary {
  story: string;
  requirements: string[];
  rules: string[];
  recovered: string[];
  ports: { central: number; api: number };
  apply_command: string;
  archive_name: string;
  folder_name: string;
}

export interface Debrief {
  solved: boolean;
  explanation: string;
  timeline: { time: string; text: string }[];
  fixes: { title: string; text: string; tradeoff: string }[];
  shortcuts: { title: string; text: string }[];
  review: string;
}

export type DebriefRequest = { code: string } | { give_up: true };

/** Erro da API com o status, para a tela escolher a mensagem. */
export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

const BASE = `${import.meta.env.BASE_URL}api`;

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${BASE}${path}`, init);
  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const message = (body as { error?: string } | null)?.error ?? "";
    throw new ApiError(response.status, message);
  }
  return body as T;
}

export const api = {
  missions: () => request<MissionSummary[]>("/missions"),
  mission: (id: string) => request<MissionDetail>(`/missions/${encodeURIComponent(id)}`),
  downloadPath: (id: string) => `${BASE}/missions/${encodeURIComponent(id)}/download`,
  debrief: (id: string, body: DebriefRequest) =>
    request<Debrief>(`/missions/${encodeURIComponent(id)}/debrief`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
};

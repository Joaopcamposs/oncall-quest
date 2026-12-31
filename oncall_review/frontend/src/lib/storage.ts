// Persistência local com prefixo obrigatório `oncall-review:`.
import type { DraftState, Grade } from "../types";

const ACTIVE_SESSION_KEY = "oncall-review:active-session";
const DRAFT_PREFIX = "oncall-review:draft:";
const FIRST_RESULTS_KEY = "oncall-review:first-results";

export interface ActiveSessionRecord {
  sessionId: string;
  scenarioTitle: string;
}

export interface FirstReviewRecord {
  score: number;
  grade: Grade;
  submittedAt: string;
}

/** Salva o identificador da partida em andamento para permitir retomar da tela inicial. */
export function saveActiveSession(record: ActiveSessionRecord): void {
  try {
    localStorage.setItem(ACTIVE_SESSION_KEY, JSON.stringify(record));
  } catch {
    // Armazenamento indisponível ou cheio: falha silenciosa.
  }
}

/** Lê a partida em andamento salva no navegador. */
export function loadActiveSession(): ActiveSessionRecord | null {
  try {
    const raw = localStorage.getItem(ACTIVE_SESSION_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<ActiveSessionRecord>;
    if (typeof parsed.sessionId === "string" && typeof parsed.scenarioTitle === "string") {
      return { sessionId: parsed.sessionId, scenarioTitle: parsed.scenarioTitle };
    }
    return null;
  } catch {
    return null;
  }
}

/** Remove o registro da partida ativa (após envio ou dispensa). */
export function clearActiveSession(sessionId?: string): void {
  try {
    if (sessionId) {
      const active = loadActiveSession();
      if (active && active.sessionId !== sessionId) return;
    }
    localStorage.removeItem(ACTIVE_SESSION_KEY);
  } catch {
    // Ignora erros de armazenamento.
  }
}

/** Carrega o rascunho salvo de uma partida em andamento. */
export function loadDraft(sessionId: string): DraftState {
  try {
    const raw = localStorage.getItem(`${DRAFT_PREFIX}${sessionId}`);
    if (!raw) return { verdict: "request_changes", comments: [] };
    const parsed = JSON.parse(raw) as Partial<DraftState>;
    const verdict = parsed.verdict === "approve" ? "approve" : "request_changes";
    const comments = Array.isArray(parsed.comments) ? parsed.comments : [];
    return { verdict, comments };
  } catch {
    return { verdict: "request_changes", comments: [] };
  }
}

/** Grava o rascunho de veredito e marcações da partida. */
export function saveDraft(sessionId: string, draft: DraftState): void {
  try {
    localStorage.setItem(`${DRAFT_PREFIX}${sessionId}`, JSON.stringify(draft));
  } catch {
    // Ignora erros de armazenamento.
  }
}

/** Apaga o rascunho após o envio definitivo. */
export function clearDraft(sessionId: string): void {
  try {
    localStorage.removeItem(`${DRAFT_PREFIX}${sessionId}`);
  } catch {
    // Ignora erros de armazenamento.
  }
}

function isValidGrade(value: unknown): value is Grade {
  return value === "S" || value === "A" || value === "B" || value === "C";
}

/** Lê as notas da primeira revisão concluída por PR neste navegador. */
export function loadFirstResults(): Record<string, FirstReviewRecord> {
  try {
    const raw = localStorage.getItem(FIRST_RESULTS_KEY);
    if (!raw) return {};
    const parsed = JSON.parse(raw) as Record<string, Partial<FirstReviewRecord>>;
    if (!parsed || typeof parsed !== "object") return {};
    const out: Record<string, FirstReviewRecord> = {};
    for (const [scenarioId, item] of Object.entries(parsed)) {
      if (
        item &&
        typeof item.score === "number" &&
        Number.isFinite(item.score) &&
        isValidGrade(item.grade) &&
        typeof item.submittedAt === "string"
      ) {
        out[scenarioId] = {
          score: item.score,
          grade: item.grade,
          submittedAt: item.submittedAt,
        };
      }
    }
    return out;
  } catch {
    return {};
  }
}

/** Registra a nota da primeira revisão de um PR; nunca sobrescreve uma já gravada. */
export function saveFirstResult(scenarioId: string, score: number, grade: Grade): void {
  try {
    const existing = loadFirstResults();
    if (existing[scenarioId]) return;
    existing[scenarioId] = {
      score,
      grade,
      submittedAt: new Date().toISOString(),
    };
    localStorage.setItem(FIRST_RESULTS_KEY, JSON.stringify(existing));
  } catch {
    // Ignora erros de armazenamento.
  }
}

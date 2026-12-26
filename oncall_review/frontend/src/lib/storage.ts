// Persistência local com prefixo obrigatório `oncall-review:`.
import type { DraftState } from "../types";

const ACTIVE_SESSION_KEY = "oncall-review:active-session";
const DRAFT_PREFIX = "oncall-review:draft:";

export interface ActiveSessionRecord {
  sessionId: string;
  scenarioTitle: string;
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

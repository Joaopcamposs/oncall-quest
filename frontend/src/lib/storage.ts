const KEY = "oncall-quest:session";

export interface StoredSession { sessionId: string; scenarioId: string }

export function loadSession(): StoredSession | null {
  try {
    const raw = localStorage.getItem(KEY);
    return raw ? (JSON.parse(raw) as StoredSession) : null;
  } catch {
    return null;
  }
}
export function saveSession(s: StoredSession) {
  localStorage.setItem(KEY, JSON.stringify(s));
}
export function clearSession() {
  localStorage.removeItem(KEY);
}

/** Artefatos já enviados ao backend (uma vez por artefato por sessão) — também usado p/ marcar "aberto". */
const openedKey = (sid: string) => `oncall-quest:opened:${sid}`;
export function loadOpened(sid: string): Set<string> {
  try {
    return new Set(JSON.parse(localStorage.getItem(openedKey(sid)) ?? "[]") as string[]);
  } catch {
    return new Set();
  }
}
export function saveOpened(sid: string, ids: Set<string>) {
  localStorage.setItem(openedKey(sid), JSON.stringify([...ids]));
}

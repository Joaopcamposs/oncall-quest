// Persistência local (localStorage) da partida em andamento e dos artefatos já abertos.
const KEY = "oncall-quest:session";

/** Partida salva no navegador. */
export interface StoredSession { sessionId: string; scenarioId: string }

/** Lê a partida salva; null se não houver ou se estiver corrompida. */
export function loadSession(): StoredSession | null {
  try {
    const raw = localStorage.getItem(KEY);
    return raw ? (JSON.parse(raw) as StoredSession) : null;
  } catch {
    return null;
  }
}
/** Guarda a partida em andamento. */
export function saveSession(s: StoredSession) {
  localStorage.setItem(KEY, JSON.stringify(s));
}
/** Apaga a partida salva e os artefatos abertos dela. */
export function clearSession() {
  const stored = loadSession();
  if (stored) localStorage.removeItem(openedKey(stored.sessionId));
  localStorage.removeItem(KEY);
}

/** Artefatos já enviados ao backend (uma vez por artefato por sessão); também marcam "aberto" na UI. */
const openedKey = (sid: string) => `oncall-quest:opened:${sid}`;
/** Ids dos artefatos já abertos nesta sessão. */
export function loadOpened(sid: string): Set<string> {
  try {
    return new Set(JSON.parse(localStorage.getItem(openedKey(sid)) ?? "[]") as string[]);
  } catch {
    return new Set();
  }
}
/** Guarda os ids dos artefatos abertos nesta sessão. */
export function saveOpened(sid: string, ids: Set<string>) {
  localStorage.setItem(openedKey(sid), JSON.stringify([...ids]));
}

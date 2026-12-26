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
/** Rascunho das respostas, por sessão e rodada (o celular costuma descartar abas). */
const draftPrefix = (sid: string) => `oncall-quest:draft:${sid}:`;
/** Respostas em rascunho (pergunta -> texto); vazio se não houver. */
export function loadDraft(sid: string, rid: string): Record<string, string> {
  try {
    const parsed: unknown = JSON.parse(localStorage.getItem(draftPrefix(sid) + rid) ?? "{}");
    if (typeof parsed !== "object" || parsed === null) return {};
    return Object.fromEntries(Object.entries(parsed).filter((e): e is [string, string] => typeof e[1] === "string"));
  } catch {
    return {};
  }
}
/** Guarda o rascunho da rodada. */
export function saveDraft(sid: string, rid: string, answers: Record<string, string>) {
  localStorage.setItem(draftPrefix(sid) + rid, JSON.stringify(answers));
}
/** Apaga o rascunho da rodada (ao concluí-la). */
export function clearDraft(sid: string, rid: string) {
  localStorage.removeItem(draftPrefix(sid) + rid);
}

/** Apaga a partida salva, os artefatos abertos e os rascunhos dela. */
export function clearSession() {
  const stored = loadSession();
  if (stored) {
    localStorage.removeItem(openedKey(stored.sessionId));
    const prefix = draftPrefix(stored.sessionId);
    for (const key of Object.keys(localStorage)) if (key.startsWith(prefix)) localStorage.removeItem(key);
  }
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

const TIMER_KEY = "oncall.timer";
const TIMER_EVENT = "oncall:timer";

/** Indica se o jogador ligou o cronômetro opcional (desligado por padrão). */
export function loadTimerEnabled(): boolean {
  try {
    return localStorage.getItem(TIMER_KEY) === "true";
  } catch {
    return false;
  }
}

/** Salva a preferência do cronômetro opcional no localStorage e notifica componentes inscritos. */
export function saveTimerEnabled(on: boolean): void {
  localStorage.setItem(TIMER_KEY, String(on));
  window.dispatchEvent(new Event(TIMER_EVENT));
}

/** Assina mudanças locais da preferência do cronômetro (mesma aba ou outras abas). */
export function subscribeTimerEnabled(listener: () => void): () => void {
  const onStorage = (e: StorageEvent) => {
    if (e.key === null || e.key === TIMER_KEY) listener();
  };
  window.addEventListener(TIMER_EVENT, listener);
  window.addEventListener("storage", onStorage);
  return () => {
    window.removeEventListener(TIMER_EVENT, listener);
    window.removeEventListener("storage", onStorage);
  };
}

const STACK_KEY = "oncall.stack";

/** Lê a última stack escolhida pelo jogador no localStorage. */
export function loadStack(): string | null {
  try {
    const raw = localStorage.getItem(STACK_KEY);
    return raw ? raw : null;
  } catch {
    return null;
  }
}

/** Salva a preferência de stack do jogador no localStorage. */
export function saveStack(id: string): void {
  localStorage.setItem(STACK_KEY, id);
}

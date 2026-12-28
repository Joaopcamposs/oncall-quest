// Persistência local (localStorage) da partida em andamento, do histórico e dos artefatos já abertos.
const KEY = "oncall-quest:session";
const HISTORY_KEY = "oncall-quest:history";
const MAX_HISTORY = 50;

/** Partida salva no navegador. */
export interface StoredSession {
  sessionId: string;
  scenarioId: string;
  stack?: string | null;
  startedAt?: string;
  practiceRoundId?: string | null;
}

/** Entrada no histórico local de partidas deste navegador. */
export interface HistoryEntry {
  sessionId: string;
  scenarioId: string;
  stack: string | null;
  startedAt: string;
  practiceRoundId: string | null;
  finished?: boolean;
}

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

function isHistoryEntry(value: unknown): value is HistoryEntry {
  if (typeof value !== "object" || value === null) return false;
  const v = value as Record<string, unknown>;
  return typeof v.sessionId === "string" && typeof v.scenarioId === "string" && typeof v.startedAt === "string";
}

/** Lê o histórico local de partidas (mais nova primeiro); vazio se ausente ou corrompido. */
export function loadHistory(): HistoryEntry[] {
  try {
    const raw = localStorage.getItem(HISTORY_KEY);
    if (!raw) return [];
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed.filter(isHistoryEntry).slice(0, MAX_HISTORY);
  } catch {
    return [];
  }
}

function writeHistory(entries: HistoryEntry[]) {
  localStorage.setItem(HISTORY_KEY, JSON.stringify(entries.slice(0, MAX_HISTORY)));
}

/** Adiciona ou move uma partida para o topo do histórico, respeitando o limite de 50 entradas. */
export function recordHistory(entry: HistoryEntry): HistoryEntry[] {
  const current = loadHistory().filter((item) => item.sessionId !== entry.sessionId);
  const next = [entry, ...current].slice(0, MAX_HISTORY);
  writeHistory(next);
  return next;
}

/** Marca uma partida do histórico como concluída, para não oferecer "Continuar" nela. */
export function markHistoryFinished(sessionId: string): void {
  const current = loadHistory();
  let changed = false;
  const next = current.map((item) => {
    if (item.sessionId !== sessionId || item.finished) return item;
    changed = true;
    return { ...item, finished: true };
  });
  if (changed) writeHistory(next);
}

/** Remove uma partida do histórico local (ex.: quando o servidor responde 404). */
export function removeHistory(sessionId: string): HistoryEntry[] {
  const next = loadHistory().filter((item) => item.sessionId !== sessionId);
  writeHistory(next);
  return next;
}

/** Atualiza `startedAt` de uma partida no histórico (ex.: após buscar `created_at` da gravação). */
export function updateHistoryStartedAt(sessionId: string, startedAt: string): HistoryEntry[] {
  const current = loadHistory();
  let changed = false;
  const next = current.map((item) => {
    if (item.sessionId !== sessionId || item.startedAt === startedAt) return item;
    changed = true;
    return { ...item, startedAt };
  });
  if (changed) writeHistory(next);
  return next;
}

/** Migra a partida salva antes da versão de histórico para a lista local, sem apagá-la. */
export function migrateSessionToHistory(): HistoryEntry[] {
  const current = loadHistory();
  const stored = loadSession();
  if (!stored || current.some((item) => item.sessionId === stored.sessionId)) return current;
  return recordHistory({
    sessionId: stored.sessionId,
    scenarioId: stored.scenarioId,
    stack: stored.stack ?? null,
    startedAt: stored.startedAt ?? new Date().toISOString(),
    practiceRoundId: stored.practiceRoundId ?? null,
  });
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

/** Apaga tudo o que o navegador guarda de uma partida (histórico, rascunhos, abertos e sessão salva se for a atual). */
export function forgetSession(sessionId: string): HistoryEntry[] {
  localStorage.removeItem(openedKey(sessionId));
  const prefix = draftPrefix(sessionId);
  for (const key of Object.keys(localStorage)) if (key.startsWith(prefix)) localStorage.removeItem(key);
  if (loadSession()?.sessionId === sessionId) localStorage.removeItem(KEY);
  return removeHistory(sessionId);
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

const PLAYER_NAME_KEY = "oncall-quest:player-name";

/** Lê o último nome usado pelo jogador no localStorage; vazio se não houver. */
export function loadPlayerName(): string {
  try {
    return localStorage.getItem(PLAYER_NAME_KEY) ?? "";
  } catch {
    return "";
  }
}

/** Salva o último nome do jogador no localStorage; remove a chave se vazio. */
export function savePlayerName(name: string): void {
  const trimmed = name.trim();
  if (trimmed) localStorage.setItem(PLAYER_NAME_KEY, trimmed);
  else localStorage.removeItem(PLAYER_NAME_KEY);
}

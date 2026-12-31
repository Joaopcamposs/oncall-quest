// Rótulos e ícones em português para tipos de artefato e dificuldade.
import type { ArtifactType, Difficulty } from "../types";

export const ARTIFACT_LABEL: Record<ArtifactType, string> = {
  dashboard: "Dashboard",
  code: "Código",
  stacktrace: "Stacktrace",
  log: "Log",
  chat: "Chat",
  config: "Config",
  diagram: "Diagrama",
  note: "Nota",
};
export const ARTIFACT_ICON: Record<ArtifactType, string> = {
  dashboard: "📊",
  code: "🧩",
  stacktrace: "💥",
  log: "📜",
  chat: "💬",
  config: "⚙️",
  diagram: "🗺️",
  note: "📝",
};
export const DIFFICULTY_LABEL: Record<Difficulty, string> = { facil: "Fácil", medio: "Médio", dificil: "Difícil" };

/** Formata data e hora em pt-BR (ex.: "27/12/2026 13:57"). */
export function formatDateTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString("pt-BR", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

/** Formata segundos em texto curto em português (ex.: "18 s", "2 min 5 s"). */
export function formatDuration(totalSeconds: number): string {
  const secs = Math.max(0, Math.round(totalSeconds));
  if (secs < 60) return `${secs} s`;
  const minutes = Math.floor(secs / 60);
  const rest = secs % 60;
  return rest === 0 ? `${minutes} min` : `${minutes} min ${rest} s`;
}

/** Extrai a data (YYYY-MM-DD) de um timestamp ISO para o nome do arquivo baixado. */
export function formatFileDate(iso: string): string {
  const match = /^(\d{4}-\d{2}-\d{2})/.exec(iso);
  if (match) return match[1]!;
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "gravacao";
  return date.toISOString().slice(0, 10);
}

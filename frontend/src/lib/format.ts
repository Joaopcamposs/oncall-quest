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

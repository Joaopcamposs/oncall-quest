// Tipos da API, espelhando docs/CONTRACT.md.
export type ArtifactType = "dashboard" | "code" | "stacktrace" | "log" | "chat" | "config" | "diagram" | "note";
export type Difficulty = "facil" | "medio" | "dificil";
export type Grade = "S" | "A" | "B" | "C";
export type RoundMode = "linear" | "graph";
export type ActionKind = "investigate" | "choice" | "reply";
export type Ending = "good" | "medium" | "bad";
export type TranscriptKind = "message" | "player" | "action";

export type HitSource = "regex" | "llm";
export type JudgeStatus = "off" | "ok" | "failed";

export interface AppConfig {
  llm_available: boolean;
  default_judge: boolean;
}

export interface LlmKeyStatus {
  enabled: boolean;
  masked: string | null;
  expires_at: string | null;
}

export interface Stack { id: string; label: string }

export interface ScenarioListItem {
  id: string;
  title: string;
  summary: string;
  difficulty: Difficulty;
  estimated_minutes: number;
  tags: string[];
  rounds_count: number;
  stacks: Stack[];
}

export type ScenarioSummary = ScenarioListItem;

export interface GlossaryEntry { term: string; definition: string }
export interface Character { id: string; name: string; role: string }

export interface ScenarioDetail extends Omit<ScenarioListItem, "rounds_count"> {
  characters?: Character[];
  glossary: GlossaryEntry[];
  rounds: { id: string; order: number; title: string }[];
}

export interface CreateSessionRequest {
  scenario_id: string;
  stack?: string;
  round_id?: string | null;
  player_name?: string | null;
}

export interface SessionCreated { session_id: string; current_round_id: string }

export interface SessionState {
  scenario_id: string;
  stack: string;
  current_round_id: string | null;
  completed_round_ids: string[];
  total_score: number;
  total_max: number;
  practice_round_id: string | null;
  player_name?: string | null;
}

export interface Artifact {
  id: string;
  type: ArtifactType;
  title: string;
  language: string | null;
  content: string;
}

export interface Question { id: string; prompt: string; max_chars: number }

export interface Round {
  id: string;
  order: number;
  title: string;
  clock: string;
  mode: RoundMode;
  narrative: string;
  artifacts: Artifact[];
  questions: Question[];
}

export interface TranscriptEntry {
  seq: number;
  kind: TranscriptKind;
  from: string;
  text: string;
}

export interface PublicAction {
  id: string;
  kind: ActionKind;
  label: string;
  prompt: string | null;
  max_chars: number | null;
}

export interface PublicProbe {
  criterion_id: string;
  question: string;
}

export interface TurnTimer {
  seconds: number;
  nudge: string;
}

export interface TurnState {
  node_id: string;
  clock: string;
  transcript: TranscriptEntry[];
  artifacts: Artifact[];
  actions: PublicAction[];
  probe: PublicProbe | null;
  timer: TurnTimer | null;
  result: RoundResult | null;
}

export interface TurnRequest {
  action_id: string;
  text?: string | null;
}

export interface CriterionResult {
  id: string;
  label: string;
  kind: "concept" | "evidence" | "penalty";
  points: number;
  earned: number;
  hit: boolean;
  partial: boolean;
  feedback: string;
  source?: HitSource | null;
  quote?: string | null;
}

export interface RoundResult {
  round_id: string;
  score: number;
  max: number;
  grade: Grade;
  ending?: Ending | null;
  judge?: JudgeStatus;
  criteria: CriterionResult[];
  explanation: string;
  next_narrative: string | null;
  next_round_id: string | null;
}

/** Origem do relatório final da partida. */
export type ReportSource = "llm" | "rules";

/** Relatório final de desempenho do jogador ao concluir a partida. */
export interface PlayerReport {
  source: ReportSource;
  headline: string;
  strengths: string[];
  gaps: string[];
  conduct: string[];
  study: string[];
}

/** Resumo da partida: só as rodadas concluídas, na ordem do cenário. */
export interface Summary {
  scenario_id: string;
  rounds: RoundResult[];
  total_score: number;
  total_max: number;
  grade: Grade;
  report?: PlayerReport | null;
}

/** Artefato aberto antes de uma resposta na gravação da partida. */
export interface RecordingArtifact {
  id: string;
  title: string;
}

/** Passo gravado dentro de uma rodada: falas exibidas, pergunta, resposta, tempo e telas abertas. */
export interface RecordingStep {
  seq: number;
  answered_at: string;
  seconds: number;
  shown: TranscriptEntry[];
  prompt: string;
  answer: string;
  opened: RecordingArtifact[];
}

/** Rodada gravada da partida. */
export interface RecordingRound {
  round_id: string;
  title: string;
  exact: boolean;
  steps: RecordingStep[];
  closing: TranscriptEntry[];
  result: RoundResult | null;
}

/** Gravação completa devolvida por GET /sessions/{session_id}/recording. */
export interface SessionRecording {
  session_id: string;
  scenario_id: string;
  stack: string;
  created_at: string;
  practice_round_id: string | null;
  player_name?: string | null;
  rounds: RecordingRound[];
}

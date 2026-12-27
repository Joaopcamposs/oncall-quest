// Tela da rodada em turnos (grafo): conversa cronológica, barra de ações, artefatos e cronômetro opcional.
import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError, isSessionGone } from "../api/client";
import { useArtifactOpens } from "../lib/artifactOpens";
import { formatTimer, useTimerEnabled, useTurnTimer } from "../lib/timer";
import type { Character, GlossaryEntry, Round, TurnState } from "../types";
import { ActionBar } from "./ActionBar";
import { Button, ErrorBox, Loading } from "./Feedback";
import { GlossaryDrawer } from "./GlossaryDrawer";
import { InvestigationPanel } from "./InvestigationPanel";
import { LlmKeyPanel } from "./LlmKeyPanel";
import { InlineMarkdown, Markdown } from "./Markdown";
import { ResultView } from "./ResultView";
import { SessionLost } from "./SessionLost";
import { Transcript, type DisplayTranscriptEntry } from "./Transcript";

interface Props {
  sessionId: string;
  round: Round;
  stackLabel?: string;
  isPractice?: boolean;
  playerName?: string | null;
  glossary: GlossaryEntry[];
  characters?: Character[];
  notice: string | null;
  onFinished: (nextRoundId: string | null) => Promise<void> | void;
  onAlreadyAnswered: () => void;
}

type GraphTab = "chat" | "investigate";

interface LocalNudge {
  afterSeq: number;
  text: string;
}

const PROBE_MAX_CHARS = 800;

interface ProbeFormProps {
  disabled: boolean;
  onSubmit: (text: string) => void;
}

/** Caixa de resposta livre exibida quando o Rafael faz uma pergunta extra antes do fim. */
function ProbeForm({ disabled, onSubmit }: ProbeFormProps) {
  const [text, setText] = useState("");
  const left = PROBE_MAX_CHARS - text.length;
  const canSend = text.trim().length > 0 && !disabled;

  return (
    <form
      aria-label="Responder pergunta extra do Rafael"
      className="space-y-3 rounded-token border border-accent bg-surface p-3.5"
      onSubmit={(e) => {
        e.preventDefault();
        if (canSend) onSubmit(text);
      }}
    >
      <div>
        <label htmlFor="probe-reply" className="mb-1.5 block text-sm font-semibold">
          Responder ao Rafael
        </label>
        <textarea
          id="probe-reply"
          value={text}
          maxLength={PROBE_MAX_CHARS}
          rows={3}
          disabled={disabled}
          autoFocus
          onChange={(e) => setText(e.target.value)}
          aria-describedby="probe-reply-cnt"
          className="w-full resize-y scroll-mt-14 scroll-mb-24 rounded-token border border-line bg-surface-2 p-2.5 text-base placeholder:text-muted disabled:opacity-60"
          placeholder="Escreva sua resposta…"
        />
        <p id="probe-reply-cnt" className={`text-right text-xs ${left < 50 ? "text-warn" : "text-muted"}`}>
          {text.length}/{PROBE_MAX_CHARS}
        </p>
      </div>
      <div className="flex flex-wrap gap-2">
        <Button type="submit" disabled={!canSend}>
          {disabled ? "Enviando…" : "Enviar"}
        </Button>
      </div>
    </form>
  );
}

/** Sala de guerra em turnos: transcrição + ações à esquerda e artefatos revelados à direita. */
export function GraphRound({ sessionId, round, stackLabel, isPractice = false, playerName = null, glossary, characters, notice, onFinished, onAlreadyAnswered }: Props) {
  const qc = useQueryClient();
  const { opened, open, flush } = useArtifactOpens(sessionId);
  const [glossaryOpen, setGlossaryOpen] = useState(false);
  const [tab, setTab] = useState<GraphTab>("chat");
  const timerEnabled = useTimerEnabled();
  const [activeTimer, setActiveTimer] = useState<{ seconds: number; nudge: string } | null>(null);
  const [localNudges, setLocalNudges] = useState<LocalNudge[]>([]);
  const [awaitingResultAck, setAwaitingResultAck] = useState(false);

  const turnQuery = useQuery({
    queryKey: ["turn", sessionId, round.id],
    queryFn: () => api.getTurn(sessionId, round.id),
  });

  const { remaining, cancel: cancelTimer } = useTurnTimer(
    timerEnabled && activeTimer ? activeTimer.seconds : null,
    () => {
      if (!activeTimer) return;
      const afterSeq = turnQuery.data?.transcript.length ?? 0;
      const text = activeTimer.nudge;
      setLocalNudges((prev) => [...prev, { afterSeq, text }]);
      setActiveTimer(null);
    },
  );

  const takeTurn = useMutation({
    mutationFn: async (vars: { action_id: string; text?: string }) => {
      await flush();
      return api.takeTurn(sessionId, round.id, { action_id: vars.action_id, text: vars.text });
    },
    onSuccess: (nextState: TurnState) => {
      qc.setQueryData(["turn", sessionId, round.id], nextState);
      if (nextState.result) {
        cancelTimer();
        setActiveTimer(null);
        setAwaitingResultAck(true);
        return;
      }
      if (timerEnabled && nextState.timer) {
        setActiveTimer({
          seconds: nextState.timer.seconds,
          nudge: nextState.timer.nudge,
        });
      }
    },
    onError: (error) => {
      if (error instanceof ApiError && error.status === 409) onAlreadyAnswered();
    },
  });

  const entries = useMemo<DisplayTranscriptEntry[]>(() => {
    const serverEntries = turnQuery.data?.transcript ?? [];
    if (localNudges.length === 0) return serverEntries;
    const merged: DisplayTranscriptEntry[] = [];
    for (let i = 0; i < serverEntries.length; i++) {
      merged.push(serverEntries[i]!);
      for (const nudge of localNudges) {
        if (nudge.afterSeq === i + 1) {
          merged.push({ seq: 10000 + merged.length, kind: "message", from: "rafael", text: nudge.text, local: true });
        }
      }
    }
    for (const nudge of localNudges) {
      if (nudge.afterSeq === 0 || nudge.afterSeq > serverEntries.length) {
        merged.push({ seq: 10000 + merged.length, kind: "message", from: "rafael", text: nudge.text, local: true });
      }
    }
    return merged;
  }, [turnQuery.data?.transcript, localNudges]);

  if (isSessionGone(turnQuery.error) || isSessionGone(takeTurn.error)) return <SessionLost />;
  if (turnQuery.isPending) return <Loading label="Carregando turnos…" />;
  if (turnQuery.isError) return <ErrorBox error={turnQuery.error} onRetry={() => turnQuery.refetch()} />;

  const turn = turnQuery.data;
  if (turn.result && !awaitingResultAck) {
    const roundResult = turn.result;
    return <ResultView result={roundResult} onNext={() => onFinished(roundResult.next_round_id)} />;
  }

  const conflict = takeTurn.error instanceof ApiError && takeTurn.error.status === 409;
  const unopenCount = turn.artifacts.filter((a) => !opened.has(a.id)).length;

  function handleAction(actionId: string, text?: string) {
    const action = turn.actions.find((a) => a.id === actionId);
    // Apenas falas do jogador (reply ou choice) cancelam o cronômetro; investigate mantém a contagem.
    if (action && (action.kind === "reply" || action.kind === "choice")) {
      cancelTimer();
      setActiveTimer(null);
    }
    takeTurn.mutate({ action_id: actionId, text });
  }

  return (
    <div className="mx-auto grid max-w-[110rem] grid-cols-[minmax(0,1fr)] gap-4 p-4 lg:h-[calc(100dvh-var(--header-h))] lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
      <div className="flex min-h-0 flex-col gap-4 max-lg:contents">
        {notice && <p role="status" className="rounded-token border border-warn bg-warn-soft p-3 text-sm">{notice}</p>}

        <header className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
          <div className="min-w-0">
            <p className="text-xs uppercase tracking-wider text-muted">
              {isPractice ? `Treino · Rodada ${round.order}` : `Rodada ${round.order}`}{stackLabel ? ` · ${stackLabel}` : ""}
            </p>
            <h1 className="text-2xl font-black"><InlineMarkdown>{round.title}</InlineMarkdown></h1>
          </div>
          <div className="flex shrink-0 flex-wrap items-center gap-2">
            {timerEnabled && remaining !== null && (
              <span
                className="tap inline-flex items-center whitespace-nowrap rounded-token border border-warn bg-warn-soft px-3 py-1 font-code text-warn"
                aria-label={`Cronômetro ${remaining} segundos`}
              >
                {formatTimer(remaining)}
              </span>
            )}
            <span
              className="tap inline-flex items-center whitespace-nowrap rounded-token border border-accent bg-accent-soft px-3 py-1 font-code text-accent"
              aria-label={`Horário em jogo ${turn.clock}`}
            >
              🕘 {turn.clock}
            </span>
            <Button variant="ghost" className="whitespace-nowrap" onClick={() => setGlossaryOpen(true)}>
              📚 Glossário
            </Button>
          </div>
        </header>

        <div role="tablist" aria-label="Seções da rodada em turnos" className="sticky top-0 z-20 -mx-4 flex border-b border-line bg-app px-4 lg:hidden">
          <button
            type="button"
            role="tab"
            id="graph-tab-chat"
            aria-selected={tab === "chat"}
            aria-controls="graph-panel-chat"
            onClick={() => setTab("chat")}
            className={`tap flex-1 border-b-2 px-2 font-code text-sm font-bold ${tab === "chat" ? "border-accent text-accent" : "border-transparent text-muted"}`}
          >
            Plantão
          </button>
          <button
            type="button"
            role="tab"
            id="graph-tab-investigate"
            aria-selected={tab === "investigate"}
            aria-controls="graph-panel-investigate"
            onClick={() => setTab("investigate")}
            className={`tap flex-1 border-b-2 px-2 font-code text-sm font-bold ${tab === "investigate" ? "border-accent text-accent" : "border-transparent text-muted"}`}
          >
            Investigar ({turn.artifacts.length}){unopenCount > 0 ? " •" : ""}
          </button>
        </div>

        <div
          role="tabpanel"
          id="graph-panel-chat"
          aria-labelledby="graph-tab-chat"
          className={`flex min-h-0 flex-1 flex-col gap-4 ${tab === "chat" ? "" : "max-lg:hidden"}`}
        >
          <div className="min-h-0 flex-1 space-y-4 overflow-y-auto lg:pr-2">
            <LlmKeyPanel sessionId={sessionId} />
            {round.narrative.trim() && (
              <section aria-label="Abertura" className="rounded-token border border-line bg-surface p-3.5 text-sm">
                <Markdown>{round.narrative}</Markdown>
              </section>
            )}
            <Transcript entries={entries} characters={characters} playerName={playerName} />
          </div>

          {turn.result ? (
            <div className="flex justify-end rounded-token border border-accent bg-surface p-3.5">
              <Button type="button" onClick={() => setAwaitingResultAck(false)}>
                Ver resultado
              </Button>
            </div>
          ) : turn.probe ? (
            <ProbeForm
              key={`${turn.probe.criterion_id}:${turn.transcript.length}`}
              disabled={takeTurn.isPending}
              onSubmit={(text) => {
                cancelTimer();
                setActiveTimer(null);
                takeTurn.mutate({ action_id: "probe", text });
              }}
            />
          ) : (
            <ActionBar
              key={`${turn.node_id}:${turn.transcript.length}`}
              actions={turn.actions}
              disabled={takeTurn.isPending}
              onAction={handleAction}
            />
          )}
          {takeTurn.isError && !conflict && <ErrorBox error={takeTurn.error} onRetry={() => takeTurn.reset()} />}
        </div>
      </div>

      <div
        role="tabpanel"
        id="graph-panel-investigate"
        aria-labelledby="graph-tab-investigate"
        className={`lg:flex lg:min-h-0 lg:flex-col ${tab === "investigate" ? "" : "max-lg:hidden"}`}
      >
        <InvestigationPanel artifacts={turn.artifacts} opened={opened} onOpen={open} />
      </div>

      <GlossaryDrawer open={glossaryOpen} onClose={() => setGlossaryOpen(false)} entries={glossary} />
    </div>
  );
}

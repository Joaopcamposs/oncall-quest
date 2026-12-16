// Tela da rodada em turnos (grafo): conversa cronológica, barra de ações e artefatos revelados aos poucos.
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError, isSessionGone } from "../api/client";
import { useArtifactOpens } from "../lib/artifactOpens";
import type { Character, GlossaryEntry, Round, TurnState } from "../types";
import { ActionBar } from "./ActionBar";
import { ErrorBox, Button, Loading } from "./Feedback";
import { GlossaryDrawer } from "./GlossaryDrawer";
import { InvestigationPanel } from "./InvestigationPanel";
import { InlineMarkdown, Markdown } from "./Markdown";
import { ResultView } from "./ResultView";
import { SessionLost } from "./SessionLost";
import { Transcript, type DisplayTranscriptEntry } from "./Transcript";

interface Props {
  sessionId: string;
  round: Round;
  glossary: GlossaryEntry[];
  characters?: Character[];
  notice: string | null;
  onFinished: (nextRoundId: string | null) => Promise<void> | void;
  onAlreadyAnswered: () => void;
}

type GraphTab = "chat" | "investigate";

/** Sala de guerra em turnos: transcrição + ações à esquerda e artefatos revelados à direita. */
export function GraphRound({ sessionId, round, glossary, characters, notice, onFinished, onAlreadyAnswered }: Props) {
  const qc = useQueryClient();
  const { opened, open, flush } = useArtifactOpens(sessionId);
  const [glossaryOpen, setGlossaryOpen] = useState(false);
  const [tab, setTab] = useState<GraphTab>("chat");

  const turnQuery = useQuery({
    queryKey: ["turn", sessionId, round.id],
    queryFn: () => api.getTurn(sessionId, round.id),
  });

  const takeTurn = useMutation({
    mutationFn: async (body: { action_id: string; text?: string }) => {
      await flush();
      return api.takeTurn(sessionId, round.id, body);
    },
    onSuccess: (nextState: TurnState) => {
      qc.setQueryData(["turn", sessionId, round.id], nextState);
    },
    onError: (error) => {
      if (error instanceof ApiError && error.status === 409) onAlreadyAnswered();
    },
  });

  if (isSessionGone(turnQuery.error) || isSessionGone(takeTurn.error)) return <SessionLost />;
  if (turnQuery.isPending) return <Loading label="Carregando turnos…" />;
  if (turnQuery.isError) return <ErrorBox error={turnQuery.error} onRetry={() => turnQuery.refetch()} />;

  const turn = turnQuery.data;
  if (turn.result) {
    const roundResult = turn.result;
    return <ResultView result={roundResult} onNext={() => onFinished(roundResult.next_round_id)} />;
  }

  const conflict = takeTurn.error instanceof ApiError && takeTurn.error.status === 409;
  const entries: DisplayTranscriptEntry[] = turn.transcript;
  const unopenCount = turn.artifacts.filter((a) => !opened.has(a.id)).length;

  return (
    <div className="mx-auto grid max-w-[110rem] grid-cols-[minmax(0,1fr)] gap-4 p-4 lg:h-[calc(100dvh-var(--header-h))] lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
      <div className="flex min-h-0 flex-col gap-4 max-lg:contents">
        {notice && <p role="status" className="rounded-token border border-warn bg-warn-soft p-3 text-sm">{notice}</p>}

        <header className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
          <div className="min-w-0">
            <p className="text-xs uppercase tracking-wider text-muted">Rodada {round.order}</p>
            <h1 className="text-2xl font-black"><InlineMarkdown>{round.title}</InlineMarkdown></h1>
          </div>
          <div className="flex shrink-0 flex-wrap items-center gap-2">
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
            {round.narrative.trim() && (
              <section aria-label="Abertura" className="rounded-token border border-line bg-surface p-3.5 text-sm">
                <Markdown>{round.narrative}</Markdown>
              </section>
            )}
            <Transcript entries={entries} characters={characters} />
          </div>

          <ActionBar
            key={`${turn.node_id}:${turn.transcript.length}`}
            actions={turn.actions}
            disabled={takeTurn.isPending}
            onAction={(actionId, text) => takeTurn.mutate({ action_id: actionId, text })}
          />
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

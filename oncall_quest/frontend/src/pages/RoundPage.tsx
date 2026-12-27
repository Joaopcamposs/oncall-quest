// Rota /play: carrega a sessão, mostra a sala de guerra da rodada atual (linear ou em turnos) e depois o resultado.
import { useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError, isSessionGone } from "../api/client";
import { useArtifactOpens } from "../lib/artifactOpens";
import { clearDraft, loadDraft, loadSession, saveDraft } from "../lib/storage";
import type { Character, GlossaryEntry, Round, RoundResult } from "../types";
import { InlineMarkdown, Markdown } from "../components/Markdown";
import { InvestigationPanel } from "../components/InvestigationPanel";
import { QuestionForm } from "../components/QuestionForm";
import { GlossaryDrawer } from "../components/GlossaryDrawer";
import { GraphRound } from "../components/GraphRound";
import { ResultView } from "../components/ResultView";
import { RoundTabPanel, RoundTabs, type TabId } from "../components/RoundTabs";
import { Button, ErrorBox, Loading } from "../components/Feedback";
import { SessionLost } from "../components/SessionLost";

/** Sem sessão salva volta ao início. A sessão é lida uma vez: se for limpa por 404, a tela de recomeço continua. */
export function RoundPage() {
  const [stored] = useState(loadSession);
  if (!stored) return <Navigate to="/" replace />;
  return <RoundLoader sessionId={stored.sessionId} scenarioId={stored.scenarioId} />;
}

function RoundLoader({ sessionId, scenarioId }: { sessionId: string; scenarioId: string }) {
  const navigate = useNavigate();
  const session = useQuery({ queryKey: ["session", sessionId], queryFn: () => api.getSession(sessionId), retry: false });
  const stackId = session.data?.stack;
  const scenario = useQuery({
    queryKey: ["scenario", scenarioId, stackId],
    queryFn: () => api.getScenario(scenarioId, stackId),
    enabled: !!stackId,
  });
  const [result, setResult] = useState<RoundResult | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const qc = useQueryClient();

  if (session.isPending) return <Loading label="Carregando plantão…" />;
  if (session.isError) {
    if (isSessionGone(session.error)) return <SessionLost />;
    return <ErrorBox error={session.error} onRetry={() => session.refetch()} />;
  }

  async function advanceAfterResult(nextRoundId: string | null) {
    // Só sai do resultado com a sessão recarregada; antes disso a rodada já respondida reapareceria.
    await qc.invalidateQueries({ queryKey: ["session", sessionId] });
    setNotice(null);
    if (nextRoundId) setResult(null);
    else navigate("/summary");
  }

  if (result) {
    return <ResultView result={result} onNext={() => advanceAfterResult(result.next_round_id)} />;
  }

  const roundId = session.data.current_round_id;
  if (!roundId) return <Navigate to="/summary" replace />;

  const stackLabel = scenario.data?.stacks.find((st) => st.id === stackId)?.label ?? stackId;
  const isPractice = session.data.practice_round_id !== null;
  const playerName = session.data.player_name ?? null;

  return (
    <RoundScreen
      key={roundId}
      sessionId={sessionId}
      roundId={roundId}
      stackLabel={stackLabel}
      isPractice={isPractice}
      playerName={playerName}
      glossary={scenario.data?.glossary ?? []}
      characters={scenario.data?.characters}
      notice={notice}
      onResult={setResult}
      onFinished={advanceAfterResult}
      onAlreadyAnswered={() => {
        // 409: a rodada já foi respondida (ex.: a conexão caiu na resposta). Recarrega a sessão e segue.
        clearDraft(sessionId, roundId);
        setNotice("Essa rodada já tinha sido respondida (talvez a conexão tenha caído). Seguimos para a rodada atual.");
        void qc.invalidateQueries({ queryKey: ["session", sessionId] });
      }}
    />
  );
}

interface ScreenProps {
  sessionId: string;
  roundId: string;
  stackLabel?: string;
  isPractice?: boolean;
  playerName?: string | null;
  glossary: GlossaryEntry[];
  characters?: Character[];
  notice: string | null;
  onResult: (r: RoundResult) => void;
  onFinished: (nextRoundId: string | null) => Promise<void>;
  onAlreadyAnswered: () => void;
}

/** Decide entre rodada em turnos (grafo) e rodada linear clássica. */
function RoundScreen({ sessionId, roundId, stackLabel, isPractice = false, playerName = null, glossary, characters, notice, onResult, onFinished, onAlreadyAnswered }: ScreenProps) {
  const round = useQuery({ queryKey: ["round", sessionId, roundId], queryFn: () => api.getRound(sessionId, roundId) });

  if (isSessionGone(round.error)) return <SessionLost />;
  if (round.isPending) return <Loading label="Carregando rodada…" />;
  if (round.isError) return <ErrorBox error={round.error} onRetry={() => round.refetch()} />;

  if (round.data.mode === "graph") {
    return (
      <GraphRound
        sessionId={sessionId}
        round={round.data}
        stackLabel={stackLabel}
        isPractice={isPractice}
        playerName={playerName}
        glossary={glossary}
        characters={characters}
        notice={notice}
        onFinished={onFinished}
        onAlreadyAnswered={onAlreadyAnswered}
      />
    );
  }

  return (
    <LinearRound
      sessionId={sessionId}
      round={round.data}
      stackLabel={stackLabel}
      isPractice={isPractice}
      glossary={glossary}
      notice={notice}
      onResult={onResult}
      onAlreadyAnswered={onAlreadyAnswered}
    />
  );
}

interface LinearProps {
  sessionId: string;
  round: Round;
  stackLabel?: string;
  isPractice?: boolean;
  glossary: GlossaryEntry[];
  notice: string | null;
  onResult: (r: RoundResult) => void;
  onAlreadyAnswered: () => void;
}

/** Sala de guerra linear: abas no celular (Caso, Investigar, Responder); no desktop, duas colunas. */
function LinearRound({ sessionId, round, stackLabel, isPractice = false, glossary, notice, onResult, onAlreadyAnswered }: LinearProps) {
  const { opened, open, flush } = useArtifactOpens(sessionId);
  const [glossaryOpen, setGlossaryOpen] = useState(false);
  const [tab, setTab] = useState<TabId>("case");
  const [initialDraft] = useState(() => loadDraft(sessionId, round.id));

  const submit = useMutation({
    // Espera as aberturas de artefato pendentes: elas valem ponto de evidência no servidor.
    mutationFn: async (answers: Record<string, string>) => {
      await flush();
      return api.submitAnswers(sessionId, round.id, answers);
    },
    onSuccess: (result) => {
      clearDraft(sessionId, round.id);
      onResult(result);
    },
    onError: (error) => {
      if (error instanceof ApiError && error.status === 409) onAlreadyAnswered();
    },
  });

  if (isSessionGone(submit.error)) return <SessionLost />;
  const conflict = submit.error instanceof ApiError && submit.error.status === 409;

  return (
    <div className="mx-auto grid max-w-[110rem] grid-cols-[minmax(0,1fr)] gap-4 p-4 lg:h-[calc(100dvh-var(--header-h))] lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
      <div className="space-y-4 max-lg:contents lg:space-y-6 lg:overflow-y-auto lg:pr-2">
        {notice && <p role="status" className="rounded-token border border-warn bg-warn-soft p-3 text-sm">{notice}</p>}
        <header className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
          <div className="min-w-0">
            <p className="text-xs uppercase tracking-wider text-muted">
              {isPractice ? `Treino · Rodada ${round.order}` : `Rodada ${round.order}`}{stackLabel ? ` · ${stackLabel}` : ""}
            </p>
            <h1 className="text-2xl font-black"><InlineMarkdown>{round.title}</InlineMarkdown></h1>
          </div>
          <div className="flex shrink-0 flex-wrap items-center gap-2">
            <span className="inline-flex items-center whitespace-nowrap rounded-token border border-accent bg-accent-soft px-3 py-1 font-code text-accent tap" aria-label={`Horário em jogo ${round.clock}`}>🕘 {round.clock}</span>
            <Button variant="ghost" className="whitespace-nowrap" onClick={() => setGlossaryOpen(true)}>📚 Glossário</Button>
          </div>
        </header>
        <RoundTabs active={tab} onChange={setTab} />
        <RoundTabPanel id="case" active={tab === "case"}>
          <section aria-label="Narrativa" className="rounded-token border border-line bg-surface p-4">
            <Markdown>{round.narrative}</Markdown>
          </section>
        </RoundTabPanel>
        <RoundTabPanel id="answer" active={tab === "answer"} className="space-y-4">
          <QuestionForm
            questions={round.questions}
            submitting={submit.isPending}
            initial={initialDraft}
            onDraft={(answers) => saveDraft(sessionId, round.id, answers)}
            onSubmit={(a) => submit.mutate(a)}
          />
          {submit.isError && !conflict && <ErrorBox error={submit.error} onRetry={() => submit.reset()} />}
        </RoundTabPanel>
      </div>
      <RoundTabPanel id="investigate" active={tab === "investigate"} className="lg:flex lg:min-h-0 lg:flex-col">
        <InvestigationPanel artifacts={round.artifacts} opened={opened} onOpen={open} />
      </RoundTabPanel>
      <GlossaryDrawer open={glossaryOpen} onClose={() => setGlossaryOpen(false)} entries={glossary} />
    </div>
  );
}

// Rota /play: carrega a sessão, mostra a sala de guerra da rodada atual e depois o resultado.
import { useCallback, useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, isSessionGone } from "../api/client";
import { loadOpened, loadSession, saveOpened } from "../lib/storage";
import type { Round, RoundResult } from "../types";
import { Markdown } from "../components/Markdown";
import { InvestigationPanel } from "../components/InvestigationPanel";
import { QuestionForm } from "../components/QuestionForm";
import { GlossaryDrawer } from "../components/GlossaryDrawer";
import { ResultView } from "../components/ResultView";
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
  const scenario = useQuery({ queryKey: ["scenario", scenarioId], queryFn: () => api.getScenario(scenarioId) });
  const [result, setResult] = useState<RoundResult | null>(null);
  const qc = useQueryClient();

  if (session.isPending) return <Loading label="Carregando plantão…" />;
  if (session.isError) {
    if (isSessionGone(session.error)) return <SessionLost />;
    return <ErrorBox error={session.error} onRetry={() => session.refetch()} />;
  }

  if (result) {
    return (
      <ResultView
        result={result}
        onNext={async () => {
          const done = !result.next_round_id;
          setResult(null);
          await qc.invalidateQueries({ queryKey: ["session", sessionId] });
          if (done) navigate("/summary");
        }}
      />
    );
  }

  const roundId = session.data.current_round_id;
  if (!roundId) return <Navigate to="/summary" replace />;

  return (
    <RoundScreen
      key={roundId}
      sessionId={sessionId}
      roundId={roundId}
      glossary={scenario.data?.glossary ?? []}
      glossaryLoading={scenario.isPending}
      onResult={setResult}
    />
  );
}

interface ScreenProps {
  sessionId: string;
  roundId: string;
  glossary: { term: string; definition: string }[];
  glossaryLoading: boolean;
  onResult: (r: RoundResult) => void;
}

function RoundScreen({ sessionId, roundId, glossary, onResult }: ScreenProps) {
  const round = useQuery({ queryKey: ["round", sessionId, roundId], queryFn: () => api.getRound(sessionId, roundId) });
  const [opened, setOpened] = useState(() => loadOpened(sessionId));
  const [glossaryOpen, setGlossaryOpen] = useState(false);

  const submit = useMutation({
    mutationFn: (answers: Record<string, string>) => api.submitAnswers(sessionId, roundId, answers),
    onSuccess: onResult,
  });

  const handleOpen = useCallback(
    (artifactId: string) => {
      setOpened((prev) => {
        if (prev.has(artifactId)) return prev;
        const next = new Set(prev).add(artifactId);
        saveOpened(sessionId, next);
        // fire-and-forget: não bloqueia a UI; falha de rede não impede a leitura
        api.openArtifact(sessionId, artifactId).catch(() => {});
        return next;
      });
    },
    [sessionId],
  );

  if (round.isPending) return <Loading label="Carregando rodada…" />;
  if (isSessionGone(round.error) || isSessionGone(submit.error)) return <SessionLost />;
  if (round.isError) return <ErrorBox error={round.error} onRetry={() => round.refetch()} />;
  const r: Round = round.data;

  return (
    <div className="mx-auto grid max-w-[110rem] grid-cols-[minmax(0,1fr)] gap-4 p-4 lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)] lg:h-[calc(100vh-3.25rem)]">
      <div className="space-y-6 lg:overflow-y-auto lg:pr-2">
        <header className="flex items-start justify-between gap-3">
          <div>
            <p className="text-xs uppercase tracking-wider text-muted">Rodada {r.order}</p>
            <h1 className="text-2xl font-black">{r.title}</h1>
          </div>
          <div className="flex items-center gap-2">
            <span className="rounded-token border border-accent bg-accent-soft px-3 py-1 font-code text-accent" aria-label={`Horário em jogo ${r.clock}`}>🕘 {r.clock}</span>
            <Button variant="ghost" onClick={() => setGlossaryOpen(true)}>📚 Glossário</Button>
          </div>
        </header>
        <section aria-label="Narrativa" className="rounded-token border border-line bg-surface p-4">
          <Markdown>{r.narrative}</Markdown>
        </section>
        <QuestionForm questions={r.questions} submitting={submit.isPending} onSubmit={(a) => submit.mutate(a)} />
        {submit.isError && <ErrorBox error={submit.error} onRetry={() => submit.reset()} />}
      </div>
      <InvestigationPanel artifacts={r.artifacts} opened={opened} onOpen={handleOpen} />
      <GlossaryDrawer open={glossaryOpen} onClose={() => setGlossaryOpen(false)} entries={glossary} />
    </div>
  );
}

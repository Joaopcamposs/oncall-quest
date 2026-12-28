// Rota /summary: nota final e nota por rodada (o título vem do cenário, pois o resultado não traz).
import { useEffect, useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api, isSessionGone } from "../api/client";
import { clearSession, loadPlayerName, loadSession, markHistoryFinished, recordHistory, saveSession } from "../lib/storage";
import { DELETED_NOTICE, DeleteSessionButton } from "../components/DeleteSessionButton";
import { Button, Empty, ErrorBox, Loading } from "../components/Feedback";
import { InlineMarkdown } from "../components/Markdown";
import { GradeBadge } from "../components/ResultView";
import { SessionLost } from "../components/SessionLost";

/** Resumo da partida; sessão perdida (404) mostra a tela de recomeço. */
export function SummaryPage() {
  const [stored] = useState(loadSession);
  const [isDeleted, setIsDeleted] = useState(false);
  const navigate = useNavigate();
  const summary = useQuery({
    queryKey: ["summary", stored?.sessionId],
    queryFn: () => api.getSummary(stored!.sessionId),
    enabled: !!stored && !isDeleted,
  });
  const session = useQuery({
    queryKey: ["session", stored?.sessionId],
    queryFn: () => api.getSession(stored!.sessionId),
    enabled: !!stored && !isDeleted,
    retry: false,
  });
  const stackId = session.data?.stack;
  const scenario = useQuery({
    queryKey: ["scenario", stored?.scenarioId, stackId],
    queryFn: () => api.getScenario(stored!.scenarioId, stackId),
    enabled: !!stored && !isDeleted && (session.isSuccess || session.isError),
  });
  const practiceAgain = useMutation({
    mutationFn: (vars: { scenarioId: string; stack?: string; roundId: string; playerName?: string | null }) =>
      api.createSession({
        scenario_id: vars.scenarioId,
        stack: vars.stack,
        round_id: vars.roundId,
        player_name: vars.playerName ?? (loadPlayerName() || undefined),
      }),
    onSuccess: (data, vars) => {
      const startedAt = new Date().toISOString();
      const stack = vars.stack ?? null;
      saveSession({
        sessionId: data.session_id,
        scenarioId: vars.scenarioId,
        stack,
        startedAt,
        practiceRoundId: vars.roundId,
      });
      recordHistory({
        sessionId: data.session_id,
        scenarioId: vars.scenarioId,
        stack,
        startedAt,
        practiceRoundId: vars.roundId,
        finished: false,
      });
      navigate("/play");
    },
  });

  useEffect(() => {
    if (stored && session.data && session.data.current_round_id === null) {
      markHistoryFinished(stored.sessionId);
    }
  }, [stored, session.data]);

  if (!stored) return <Navigate to="/" replace />;
  if (summary.isPending || session.isPending || scenario.isPending) return <Loading label="Calculando resultado final…" />;
  if (!isDeleted && (isSessionGone(summary.error) || isSessionGone(session.error))) return <SessionLost />;
  if (summary.isError) return <ErrorBox error={summary.error} onRetry={() => summary.refetch()} />;
  const s = summary.data;
  const roundTitle = (id: string) => scenario.data?.rounds.find((r) => r.id === id);
  const stackLabel = scenario.data?.stacks.find((st) => st.id === stackId)?.label ?? stackId;
  const practiceRoundId = session.data?.practice_round_id ?? null;
  const practiceInfo = practiceRoundId ? roundTitle(practiceRoundId) : undefined;

  return (
    <div className="mx-auto max-w-3xl space-y-8 p-4 md:p-8">
      <header className="flex flex-col items-center gap-3 text-center">
        <p className="text-sm uppercase tracking-wider text-muted">
          {practiceRoundId ? "Treino encerrado" : "Plantão encerrado"}
        </p>
        <div className="flex flex-wrap items-center justify-center gap-2">
          {stackLabel && (
            <p className="rounded-full border border-line bg-surface px-3 py-0.5 font-code text-xs text-muted">{stackLabel}</p>
          )}
          {practiceRoundId && (
            <p className="rounded-full border border-accent bg-accent-soft px-3 py-0.5 font-code text-xs text-accent">
              Treino da rodada {practiceInfo?.order ?? practiceRoundId}
            </p>
          )}
        </div>
        <GradeBadge grade={s.grade} />
        <h1 className="text-2xl font-bold">{s.total_score} / {s.total_max} pontos</h1>
      </header>

      <section aria-label="Por rodada">
        <h2 className="mb-3 text-lg font-bold">Por rodada</h2>
        {s.rounds.length === 0 ? (
          <Empty>Nenhuma rodada concluída.</Empty>
        ) : (
          <ol className="space-y-2">
            {s.rounds.map((r, i) => {
              const info = roundTitle(r.round_id);
              return (
                <li key={r.round_id} className="flex items-center gap-4 rounded-token border border-line bg-surface p-3">
                  <GradeBadge grade={r.grade} size="md" />
                  <div className="min-w-0 flex-1">
                    <p className="font-semibold">Rodada {info?.order ?? i + 1}{info && <>: <InlineMarkdown>{info.title}</InlineMarkdown></>}</p>
                    <p className="text-sm text-muted">{r.score} / {r.max} pontos</p>
                  </div>
                </li>
              );
            })}
          </ol>
        )}
      </section>

      {s.report && (
        <section aria-label="Relatório do plantão" className="space-y-4 rounded-token border border-line bg-surface p-4 md:p-6">
          <div className="space-y-1">
            <h2 className="text-lg font-bold">Relatório do plantão</h2>
            <p className="text-sm text-ink">{s.report.headline}</p>
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            {[
              { title: "Pontos fortes", items: s.report.strengths },
              { title: "Lacunas", items: s.report.gaps },
              { title: "Conduta no incidente", items: s.report.conduct },
              { title: "O que estudar", items: s.report.study },
            ]
              .filter((sec) => sec.items.length > 0)
              .map((sec) => (
                <div key={sec.title} className="space-y-2 rounded-token border border-line/60 bg-bg/50 p-3">
                  <h3 className="text-sm font-semibold">{sec.title}</h3>
                  <ul className="list-disc space-y-1 pl-4 text-sm text-muted">
                    {sec.items.map((item, idx) => (
                      <li key={`${sec.title}-${idx}`}>{item}</li>
                    ))}
                  </ul>
                </div>
              ))}
          </div>

          {s.report.source === "rules" && (
            <p className="text-xs text-muted">Relatório gerado sem LLM</p>
          )}
        </section>
      )}

      {practiceAgain.isError && <ErrorBox error={practiceAgain.error} />}

      <div className="flex flex-wrap justify-center gap-2">
        <Button variant="ghost" onClick={() => navigate(`/replay/${stored.sessionId}`)}>
          Rever partida
        </Button>
        {practiceRoundId && (
          <Button
            disabled={practiceAgain.isPending}
            onClick={() =>
              practiceAgain.mutate({
                scenarioId: stored.scenarioId,
                stack: stackId,
                roundId: practiceRoundId,
                playerName: session.data?.player_name,
              })
            }
          >
            {practiceAgain.isPending ? "Iniciando…" : "Treinar de novo"}
          </Button>
        )}
        <Button variant={practiceRoundId ? "ghost" : "primary"} onClick={() => { clearSession(); navigate("/"); }}>
          Jogar de novo
        </Button>
        <DeleteSessionButton
          sessionId={stored.sessionId}
          onDeleted={() => {
            setIsDeleted(true);
            navigate("/", { replace: true, state: { notice: DELETED_NOTICE } });
          }}
        />
      </div>
    </div>
  );
}

// Rota /replay/:sessionId: exibe a gravação passo a passo da partida, treino por rodada e download em JSON.
import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, isSessionGone } from "../api/client";
import { formatDateTime, formatDuration, formatFileDate } from "../lib/format";
import {
  clearSession,
  loadPlayerName,
  loadSession,
  markHistoryFinished,
  recordHistory,
  removeHistory,
  saveSession,
} from "../lib/storage";
import type { Character, RecordingRound, SessionRecording } from "../types";
import { DELETED_NOTICE, DeleteSessionButton } from "../components/DeleteSessionButton";
import { Button, Empty, ErrorBox, Loading } from "../components/Feedback";
import { InlineMarkdown } from "../components/Markdown";
import { ResultDetails } from "../components/ResultView";
import { Transcript } from "../components/Transcript";

const GONE_NOTICE = "Essa partida não existe mais no servidor e foi removida do histórico.";

/** Dispara o download da gravação em JSON no navegador. */
function downloadRecording(recording: SessionRecording) {
  const filename = `oncall-quest-${formatFileDate(recording.created_at)}.json`;
  const blob = new Blob([JSON.stringify(recording, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

interface RoundSectionProps {
  round: RecordingRound;
  orderLabel: string;
  expanded: boolean;
  onToggle: () => void;
  characters?: Character[];
  playerName?: string | null;
  training: boolean;
  onPractice: () => void;
}

/** Seção recolhível de uma rodada gravada: conversa, passos com tempo/telas abertas e resultado. */
function ReplayRoundSection({
  round,
  orderLabel,
  expanded,
  onToggle,
  characters,
  playerName,
  training,
  onPractice,
}: RoundSectionProps) {
  const panelId = `replay-round-${round.round_id}`;
  const playerLabel = playerName?.trim() || "Você";

  return (
    <section aria-label={`${orderLabel}: ${round.title}`} className="rounded-token border border-line bg-surface">
      <div className="flex flex-wrap items-center justify-between gap-2 p-3 sm:p-4">
        <button
          type="button"
          aria-expanded={expanded}
          aria-controls={panelId}
          onClick={onToggle}
          className="tap flex min-w-0 flex-1 items-center gap-2 text-left font-code text-base font-bold"
        >
          <span aria-hidden className="text-muted">{expanded ? "▾" : "▸"}</span>
          <span className="min-w-0 truncate">
            {orderLabel}: <InlineMarkdown>{round.title}</InlineMarkdown>
          </span>
        </button>
        <div className="flex shrink-0 flex-wrap items-center gap-2">
          {round.result && (
            <span className="rounded-full border border-line bg-surface-2 px-2.5 py-0.5 font-code text-xs text-muted">
              Nota {round.result.grade} · {round.result.score}/{round.result.max}
            </span>
          )}
          <Button variant="ghost" disabled={training} onClick={onPractice}>
            {training ? "Iniciando…" : "Treinar esta rodada"}
          </Button>
        </div>
      </div>

      {expanded && (
        <div id={panelId} className="space-y-6 border-t border-line p-3 sm:p-5">
          {!round.exact && (
            <p role="status" className="rounded-token border border-warn bg-warn-soft p-3 text-sm text-warn">
              Esta partida é anterior à gravação: as falas foram remontadas com o roteiro atual.
            </p>
          )}

          <ol className="space-y-5">
            {round.steps.map((step) => (
              <li key={step.seq} className="space-y-3">
                {step.shown.length > 0 && (
                  <Transcript entries={step.shown} characters={characters} playerName={playerName} autoScroll={false} />
                )}

                <div className="ml-2 space-y-2 rounded-token border border-accent bg-accent-soft p-3 sm:ml-6 sm:p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted">
                    <span className="min-w-0 break-words font-code font-semibold text-fg">{playerLabel}</span>
                    <span className="rounded-full border border-line bg-surface px-2 py-0.5 font-code">
                      {formatDuration(step.seconds)}
                    </span>
                  </div>
                  <p className="text-xs font-semibold text-muted">
                    <InlineMarkdown>{step.prompt}</InlineMarkdown>
                  </p>
                  <p className="whitespace-pre-wrap break-words text-sm text-fg">{step.answer}</p>
                  {step.opened.length > 0 && (
                    <div className="pt-1">
                      <p className="mb-1 text-xs text-muted">Telas abertas antes desta resposta:</p>
                      <ul className="flex flex-wrap gap-1.5" aria-label="Telas abertas antes desta resposta">
                        {step.opened.map((art) => (
                          <li
                            key={art.id}
                            className="rounded-full border border-line bg-surface px-2.5 py-0.5 text-xs text-fg"
                          >
                            <InlineMarkdown>{art.title}</InlineMarkdown>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>
              </li>
            ))}
          </ol>

          {round.closing.length > 0 && (
            <div className="space-y-2">
              <h3 className="font-code text-xs font-bold uppercase tracking-wider text-muted">Desfecho</h3>
              <Transcript entries={round.closing} characters={characters} playerName={playerName} autoScroll={false} />
            </div>
          )}

          {round.result && (
            <div className="border-t border-line pt-6">
              <h3 className="mb-4 font-code text-sm font-bold uppercase tracking-wider text-muted">Avaliação da rodada</h3>
              <ResultDetails result={round.result} showNextNarrative={false} />
            </div>
          )}
        </div>
      )}
    </section>
  );
}

/** Rota `/replay/:sessionId`. */
export function ReplayPage() {
  const { sessionId = "" } = useParams();
  const navigate = useNavigate();
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});
  const deletedRef = useRef(false);

  const recording = useQuery({
    queryKey: ["recording", sessionId],
    queryFn: () => api.getRecording(sessionId),
    enabled: !!sessionId,
    retry: false,
  });

  const session = useQuery({
    queryKey: ["session", sessionId],
    queryFn: () => api.getSession(sessionId),
    enabled: !!sessionId && recording.isSuccess,
    retry: false,
  });

  const scenario = useQuery({
    queryKey: ["scenario", recording.data?.scenario_id, recording.data?.stack],
    queryFn: () => api.getScenario(recording.data!.scenario_id, recording.data!.stack),
    enabled: !!recording.data,
  });

  useEffect(() => {
    if (deletedRef.current || !sessionId || !isSessionGone(recording.error)) return;
    removeHistory(sessionId);
    if (loadSession()?.sessionId === sessionId) clearSession();
    navigate("/", { replace: true, state: { notice: GONE_NOTICE } });
  }, [recording.error, sessionId, navigate]);

  useEffect(() => {
    if (session.data && session.data.current_round_id === null) {
      markHistoryFinished(sessionId);
    }
  }, [session.data, sessionId]);

  const startNew = useMutation({
    mutationFn: (vars: { scenarioId: string; stack: string; roundId?: string | null; playerName?: string | null }) =>
      api.createSession({
        scenario_id: vars.scenarioId,
        stack: vars.stack,
        round_id: vars.roundId,
        player_name: vars.playerName ?? (loadPlayerName() || undefined),
      }),
    onSuccess: (data, vars) => {
      const startedAt = new Date().toISOString();
      const practiceRoundId = vars.roundId ?? null;
      saveSession({
        sessionId: data.session_id,
        scenarioId: vars.scenarioId,
        stack: vars.stack,
        startedAt,
        practiceRoundId,
      });
      recordHistory({
        sessionId: data.session_id,
        scenarioId: vars.scenarioId,
        stack: vars.stack,
        startedAt,
        practiceRoundId,
        finished: false,
      });
      navigate("/play");
    },
  });

  if (recording.isPending) return <Loading label="Carregando gravação…" />;
  if (isSessionGone(recording.error)) return <Loading label="Voltando ao início…" />;
  if (recording.isError) return <ErrorBox error={recording.error} onRetry={() => recording.refetch()} />;

  const rec = recording.data;
  const scenarioTitle = scenario.data?.title ?? rec.scenario_id;
  const stackLabel = scenario.data?.stacks.find((st) => st.id === rec.stack)?.label ?? rec.stack;
  const roundOrder = (roundId: string, fallbackIndex: number) =>
    scenario.data?.rounds.find((r) => r.id === roundId)?.order ?? fallbackIndex + 1;
  const practiceOrder = rec.practice_round_id
    ? scenario.data?.rounds.find((r) => r.id === rec.practice_round_id)?.order
    : undefined;
  const canContinue = session.data ? session.data.current_round_id !== null : false;

  function handleContinue() {
    saveSession({
      sessionId: rec.session_id,
      scenarioId: rec.scenario_id,
      stack: rec.stack,
      startedAt: rec.created_at,
      practiceRoundId: rec.practice_round_id,
    });
    navigate("/play");
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6 p-4 md:p-8">
      <Link to="/" className="tap inline-flex items-center font-code text-sm text-accent hover:underline">
        ← Minhas partidas
      </Link>

      <header className="space-y-4 rounded-token border border-line bg-surface p-4 sm:p-5">
        <div className="min-w-0 space-y-1">
          <p className="text-xs uppercase tracking-wider text-muted">Rever partida</p>
          <h1 className="text-2xl font-black break-words">{scenarioTitle}</h1>
          <div className="flex flex-wrap items-center gap-2 pt-1 text-xs text-muted">
            <span>{formatDateTime(rec.created_at)}</span>
            <span className="rounded-full border border-line bg-surface-2 px-2.5 py-0.5 font-code">{stackLabel}</span>
            {rec.practice_round_id && (
              <span className="rounded-full border border-accent bg-accent-soft px-2.5 py-0.5 font-code text-accent">
                Treino da rodada {practiceOrder ?? rec.practice_round_id}
              </span>
            )}
          </div>
        </div>

        <div className="flex flex-wrap gap-2">
          {canContinue && (
            <Button onClick={handleContinue}>Continuar</Button>
          )}
          <Button
            variant={canContinue ? "ghost" : "primary"}
            disabled={startNew.isPending}
            onClick={() => startNew.mutate({ scenarioId: rec.scenario_id, stack: rec.stack, playerName: rec.player_name })}
          >
            {startNew.isPending && !startNew.variables?.roundId ? "Iniciando…" : "Jogar tudo de novo"}
          </Button>
          <Button variant="ghost" onClick={() => downloadRecording(rec)}>
            Baixar gravação
          </Button>
          <DeleteSessionButton
            sessionId={rec.session_id}
            onDeleted={() => {
              deletedRef.current = true;
              navigate("/", { replace: true, state: { notice: DELETED_NOTICE } });
            }}
          />
        </div>

        {startNew.isError && <ErrorBox error={startNew.error} />}
      </header>

      {rec.rounds.length === 0 ? (
        <Empty>Nenhuma resposta registrada nesta partida ainda.</Empty>
      ) : (
        <div className="space-y-4">
          {rec.rounds.map((round, idx) => {
            const isOpen = expanded[round.round_id] ?? idx === 0;
            const order = roundOrder(round.round_id, idx);
            return (
              <ReplayRoundSection
                key={round.round_id}
                round={round}
                orderLabel={`Rodada ${order}`}
                expanded={isOpen}
                onToggle={() => setExpanded((prev) => ({ ...prev, [round.round_id]: !isOpen }))}
                characters={scenario.data?.characters}
                playerName={rec.player_name}
                training={startNew.isPending && startNew.variables?.roundId === round.round_id}
                onPractice={() =>
                  startNew.mutate({
                    scenarioId: rec.scenario_id,
                    stack: rec.stack,
                    roundId: round.round_id,
                    playerName: rec.player_name,
                  })
                }
              />
            );
          })}
        </div>
      )}
    </div>
  );
}

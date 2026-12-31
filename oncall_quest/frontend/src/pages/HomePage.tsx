// Tela inicial: lista de cenários, histórico local, início de partida e retomada da sessão salva.
import { useEffect, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useLocation, useNavigate } from "react-router-dom";
import { api } from "../api/client";
import {
  clearSession,
  loadHistory,
  loadPlayerName,
  loadSession,
  loadStack,
  migrateSessionToHistory,
  recordHistory,
  savePlayerName,
  saveSession,
  saveStack,
  updateHistoryStartedAt,
  type HistoryEntry,
} from "../lib/storage";
import { DIFFICULTY_LABEL, formatDateTime } from "../lib/format";
import { DELETED_NOTICE, DeleteSessionButton } from "../components/DeleteSessionButton";
import { Button, Empty, ErrorBox, Loading } from "../components/Feedback";

/** Rota `/`. */
export function HomePage() {
  const navigate = useNavigate();
  const location = useLocation();
  const routeNotice = (location.state as { notice?: string } | null)?.notice ?? null;
  const scenarios = useQuery({ queryKey: ["scenarios"], queryFn: api.listScenarios });
  const [stored, setStored] = useState(loadSession);
  const [localNotice, setLocalNotice] = useState<string | null>(null);
  const statusNotice = localNotice ?? routeNotice;
  const [migration] = useState<{ entries: HistoryEntry[]; migratedSessionId: string | null }>(() => {
    const before = loadHistory();
    const s = loadSession();
    const needsMigration = !!s && !before.some((item) => item.sessionId === s.sessionId);
    const entries = migrateSessionToHistory();
    return { entries, migratedSessionId: needsMigration ? s.sessionId : null };
  });
  const [history, setHistory] = useState<HistoryEntry[]>(migration.entries);
  const [savedStack, setSavedStack] = useState<string | null>(loadStack);
  const [playerName, setPlayerName] = useState<string>(loadPlayerName);
  const [selectedByScenario, setSelectedByScenario] = useState<Record<string, string>>({});

  useEffect(() => {
    const sid = migration.migratedSessionId;
    if (!sid) return;
    let active = true;
    api.getRecording(sid)
      .then((rec) => {
        if (!active || !rec.created_at) return;
        setHistory(updateHistoryStartedAt(sid, rec.created_at));
      })
      .catch(() => {
        /* se a gravação falhar, mantém a hora atual da migração */
      });
    return () => { active = false; };
  }, [migration.migratedSessionId]);

  const start = useMutation({
    mutationFn: (vars: { scenarioId: string; stack?: string; playerName: string }) =>
      api.createSession({
        scenario_id: vars.scenarioId,
        stack: vars.stack,
        player_name: vars.playerName.trim() || undefined,
      }),
    onSuccess: (data, vars) => {
      savePlayerName(vars.playerName);
      const startedAt = new Date().toISOString();
      const stack = vars.stack ?? null;
      saveSession({ sessionId: data.session_id, scenarioId: vars.scenarioId, stack, startedAt, practiceRoundId: null });
      setHistory(
        recordHistory({
          sessionId: data.session_id,
          scenarioId: vars.scenarioId,
          stack,
          startedAt,
          practiceRoundId: null,
          finished: false,
        }),
      );
      navigate("/play");
    },
  });

  const resumeTitle = stored && scenarios.data?.find((s) => s.id === stored.scenarioId)?.title;

  function activeStackFor(scenarioId: string, stacks: { id: string; label: string }[]): string | undefined {
    const chosen = selectedByScenario[scenarioId] ?? savedStack;
    if (chosen && stacks.some((st) => st.id === chosen)) return chosen;
    return stacks[0]?.id;
  }

  function handleContinueHistory(entry: HistoryEntry) {
    saveSession({
      sessionId: entry.sessionId,
      scenarioId: entry.scenarioId,
      stack: entry.stack,
      startedAt: entry.startedAt,
      practiceRoundId: entry.practiceRoundId,
    });
    navigate("/play");
  }

  function stackLabelFor(scenarioId: string, stackId: string | null): string | null {
    if (!stackId) return null;
    const scenario = scenarios.data?.find((s) => s.id === scenarioId);
    return scenario?.stacks.find((st) => st.id === stackId)?.label ?? stackId;
  }

  return (
    <div className="mx-auto max-w-4xl p-4 md:p-8">
      <a href="/" className="tap mb-4 inline-flex items-center font-code text-sm text-accent hover:underline">← Todos os jogos</a>
      <h1 className="text-3xl font-black">Plantão on-call</h1>
      <p className="mt-2 text-muted">Investigue incidentes reais de produção, responda como engenheiro de plantão e receba a avaliação por critério.</p>

      {statusNotice && (
        <p role="status" className="mt-4 rounded-token border border-warn bg-warn-soft p-3 text-sm text-warn">
          {statusNotice}
        </p>
      )}

      {stored && (
        <div className="mt-6 flex flex-wrap items-center justify-between gap-3 rounded-token border border-accent bg-accent-soft p-4">
          <p>Você tem um plantão em andamento{resumeTitle ? `: ${resumeTitle}` : ""}.</p>
          <div className="flex flex-wrap gap-2">
            <Button onClick={() => navigate("/play")}>Retomar plantão</Button>
            <Button variant="ghost" onClick={() => { clearSession(); setStored(null); }}>Descartar</Button>
          </div>
        </div>
      )}

      <div className="mt-8 rounded-token border border-line bg-surface p-4">
        <label htmlFor="player-name" className="block text-sm font-semibold">
          Seu nome no plantão
        </label>
        <input
          id="player-name"
          type="text"
          value={playerName}
          maxLength={40}
          autoComplete="nickname"
          aria-describedby="player-name-help"
          placeholder="Ex.: Ana, Alex, dev-de-plantao"
          onChange={(e) => setPlayerName(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") e.preventDefault();
          }}
          className="tap mt-1.5 w-full max-w-md rounded-token border border-line bg-surface-2 px-3 py-2 text-base placeholder:text-muted"
        />
        <p id="player-name-help" className="mt-1.5 text-xs text-muted">
          Opcional. Aparece nas suas falas e fica gravado com a partida. Pode ser um apelido.
        </p>
      </div>

      <p className="mt-6 rounded-token border border-line bg-surface p-3 text-sm text-muted">
        Suas respostas ficam gravadas para você rever a partida e para melhorar o jogo. Elas são apagadas 90 dias depois do início, ou antes, se você apagar. Não escreva dados da sua empresa nem de outras pessoas.
      </p>

      <h2 className="mt-8 mb-3 text-xl font-bold">Cenários</h2>
      {scenarios.isPending && <Loading label="Carregando cenários…" />}
      {scenarios.isError && <ErrorBox error={scenarios.error} onRetry={() => scenarios.refetch()} />}
      {scenarios.isSuccess && scenarios.data.length === 0 && <Empty>Nenhum cenário disponível ainda.</Empty>}
      {start.isError && <ErrorBox error={start.error} />}

      <ul className="grid gap-4 sm:grid-cols-2">
        {scenarios.data?.map((s) => {
          const activeStack = activeStackFor(s.id, s.stacks);
          return (
            <li key={s.id} className="flex flex-col rounded-token border border-line bg-surface p-5 shadow-token">
              <h3 className="text-lg font-bold">{s.title}</h3>
              <p className="mt-1 flex-1 text-sm text-muted">{s.summary}</p>
              <p className="mt-3 text-xs text-muted">
                {DIFFICULTY_LABEL[s.difficulty]} · ~{s.estimated_minutes} min · {s.rounds_count} rodadas
              </p>
              <ul className="mt-2 flex flex-wrap gap-1.5" aria-label="Tecnologias">
                {s.tags.map((t) => <li key={t} className="rounded-full border border-line px-2 py-0.5 text-xs text-muted">{t}</li>)}
              </ul>
              {s.stacks.length > 1 && (
                <div className="mt-3">
                  <p className="mb-1.5 text-xs font-semibold text-muted">Linguagem da quest</p>
                  <div role="radiogroup" aria-label="Linguagem da quest" className="flex flex-wrap gap-1.5">
                    {s.stacks.map((st) => {
                      const selected = st.id === activeStack;
                      return (
                        <button
                          key={st.id}
                          type="button"
                          role="radio"
                          aria-checked={selected}
                          onClick={() => {
                            setSelectedByScenario((prev) => ({ ...prev, [s.id]: st.id }));
                            setSavedStack(st.id);
                            saveStack(st.id);
                          }}
                          className={`tap rounded-token border px-2.5 py-1 font-code text-xs transition-colors ${
                            selected
                              ? "border-accent bg-accent-soft text-accent font-semibold"
                              : "border-line bg-surface-2 text-muted hover:border-accent"
                          }`}
                        >
                          {st.label}
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}
              <Button
                className="mt-4"
                disabled={start.isPending}
                onClick={() => start.mutate({ scenarioId: s.id, stack: activeStack, playerName })}
              >
                {start.isPending && start.variables?.scenarioId === s.id ? "Iniciando…" : "Iniciar plantão"}
              </Button>
            </li>
          );
        })}
      </ul>

      {history.length > 0 && (
        <section aria-label="Minhas partidas" className="mt-10">
          <h2 className="mb-3 text-xl font-bold">Minhas partidas</h2>
          <ul className="space-y-3">
            {history.map((entry) => {
              const title = scenarios.data?.find((s) => s.id === entry.scenarioId)?.title ?? entry.scenarioId;
              const stackLabel = stackLabelFor(entry.scenarioId, entry.stack);
              const practiceLabel = entry.practiceRoundId
                ? `treino da rodada ${entry.practiceRoundId.replace(/^[^\d]*0*/, "") || entry.practiceRoundId}`
                : null;
              return (
                <li
                  key={entry.sessionId}
                  className="flex flex-col gap-3 rounded-token border border-line bg-surface p-4 sm:flex-row sm:items-center sm:justify-between"
                >
                  <div className="min-w-0 flex-1 space-y-1">
                    <p className="font-semibold break-words">{title}</p>
                    <p className="flex flex-wrap items-center gap-2 text-xs text-muted">
                      <span>{formatDateTime(entry.startedAt)}</span>
                      {stackLabel && (
                        <span className="rounded-full border border-line bg-surface-2 px-2 py-0.5 font-code">
                          {stackLabel}
                        </span>
                      )}
                      {practiceLabel && (
                        <span className="rounded-full border border-accent bg-accent-soft px-2 py-0.5 font-code text-accent">
                          {practiceLabel}
                        </span>
                      )}
                    </p>
                  </div>
                  <div className="flex min-w-0 shrink-0 flex-wrap items-start gap-2">
                    {!entry.finished && (
                      <Button variant="ghost" onClick={() => handleContinueHistory(entry)}>
                        Continuar
                      </Button>
                    )}
                    <Button onClick={() => navigate(`/replay/${entry.sessionId}`)}>
                      Rever
                    </Button>
                    <DeleteSessionButton
                      sessionId={entry.sessionId}
                      label="Apagar"
                      ariaLabel={`Apagar ${title} de ${formatDateTime(entry.startedAt)}`}
                      onDeleted={() => {
                        setHistory(loadHistory());
                        if (stored?.sessionId === entry.sessionId) setStored(null);
                        setLocalNotice(DELETED_NOTICE);
                      }}
                    />
                  </div>
                </li>
              );
            })}
          </ul>
        </section>
      )}
    </div>
  );
}

// Tela inicial: lista de cenários, início de partida e retomada da sessão salva.
import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { clearSession, loadSession, loadStack, saveSession, saveStack } from "../lib/storage";
import { DIFFICULTY_LABEL } from "../lib/format";
import { Button, Empty, ErrorBox, Loading } from "../components/Feedback";

/** Rota `/`. */
export function HomePage() {
  const navigate = useNavigate();
  const scenarios = useQuery({ queryKey: ["scenarios"], queryFn: api.listScenarios });
  const stored = loadSession();
  const [savedStack, setSavedStack] = useState<string | null>(loadStack);
  const [selectedByScenario, setSelectedByScenario] = useState<Record<string, string>>({});

  const start = useMutation({
    mutationFn: (vars: { scenarioId: string; stack?: string }) => api.createSession(vars.scenarioId, vars.stack),
    onSuccess: (data, vars) => {
      saveSession({ sessionId: data.session_id, scenarioId: vars.scenarioId });
      navigate("/play");
    },
  });

  const resumeTitle = stored && scenarios.data?.find((s) => s.id === stored.scenarioId)?.title;

  function activeStackFor(scenarioId: string, stacks: { id: string; label: string }[]): string | undefined {
    const chosen = selectedByScenario[scenarioId] ?? savedStack;
    if (chosen && stacks.some((st) => st.id === chosen)) return chosen;
    return stacks[0]?.id;
  }

  return (
    <div className="mx-auto max-w-4xl p-4 md:p-8">
      <a href="/" className="tap mb-4 inline-flex items-center font-code text-sm text-accent hover:underline">← Todos os jogos</a>
      <h1 className="text-3xl font-black">Plantão on-call</h1>
      <p className="mt-2 text-muted">Investigue incidentes reais de produção, responda como engenheiro de plantão e receba a avaliação por critério.</p>

      {stored && (
        <div className="mt-6 flex flex-wrap items-center justify-between gap-3 rounded-token border border-accent bg-accent-soft p-4">
          <p>Você tem um plantão em andamento{resumeTitle ? `: ${resumeTitle}` : ""}.</p>
          <div className="flex gap-2">
            <Button onClick={() => navigate("/play")}>Retomar plantão</Button>
            <Button variant="ghost" onClick={() => { clearSession(); navigate(0); }}>Descartar</Button>
          </div>
        </div>
      )}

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
                onClick={() => start.mutate({ scenarioId: s.id, stack: activeStack })}
              >
                {start.isPending && start.variables?.scenarioId === s.id ? "Iniciando…" : "Iniciar plantão"}
              </Button>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

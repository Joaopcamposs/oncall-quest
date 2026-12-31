// Tela inicial do módulo: apresenta o jogo e lista os cenários disponíveis.
import { useEffect, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { createSession, fetchScenarios } from "../api/client";
import { AppHeader } from "../components/AppHeader";
import { LAST_SESSION_KEY } from "../lib/format";
import { strings } from "../strings";
import type { Difficulty, ScenarioSummary } from "../types";

function difficultyClass(difficulty: Difficulty): string {
  return difficulty === "hard"
    ? "border-danger bg-danger-soft text-danger"
    : "border-warn bg-warn-soft text-warn";
}

/** Rota `/`: seleção de cenário. */
export function HomePage() {
  const navigate = useNavigate();
  const location = useLocation();
  const deletedNotice =
    Boolean((location.state as { sessionDeleted?: boolean } | null)?.sessionDeleted);
  const [scenarios, setScenarios] = useState<ScenarioSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [startingId, setStartingId] = useState<string | null>(null);
  const [lastSessionId] = useState<string | null>(() => {
    try {
      return localStorage.getItem(LAST_SESSION_KEY);
    } catch {
      return null;
    }
  });

  function load() {
    setLoading(true);
    setError(null);
    void fetchScenarios()
      .then((list) => {
        setScenarios(list);
      })
      .catch(() => {
        setError(strings.loadingScenariosError);
      })
      .finally(() => {
        setLoading(false);
      });
  }

  useEffect(() => {
    let cancelled = false;
    fetchScenarios()
      .then((list) => {
        if (!cancelled) setScenarios(list);
      })
      .catch(() => {
        if (!cancelled) setError(strings.loadingScenariosError);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  async function handleStart(scenarioId: string) {
    setStartingId(scenarioId);
    setError(null);
    try {
      const { session_id } = await createSession(scenarioId);
      try {
        localStorage.setItem(LAST_SESSION_KEY, session_id);
      } catch {
        // Segue normalmente se localStorage estiver bloqueado.
      }
      navigate(`/play/${session_id}`);
    } catch {
      setError(strings.loadingScenariosError);
      setStartingId(null);
    }
  }

  return (
    <div className="min-h-screen bg-app text-fg">
      <AppHeader subtitle={strings.title} />

      <main className="mx-auto max-w-5xl px-4 py-8 sm:py-12">
        <div className="border-b border-line pb-6">
          <h1 className="text-3xl font-bold text-fg sm:text-4xl">{strings.title}</h1>
          <p className="mt-3 max-w-2xl text-sm leading-relaxed text-muted sm:text-base">
            {strings.intro}
          </p>
          <div className="mt-4 flex flex-wrap gap-2">
            {lastSessionId && (
              <button
                type="button"
                onClick={() => navigate(`/play/${lastSessionId}`)}
                className="tap cursor-pointer rounded-token border border-accent bg-accent-soft px-4 py-2 font-code text-xs font-bold text-accent hover:bg-accent hover:text-on-accent"
              >
                {strings.continueSavedSession} →
              </button>
            )}
          </div>
        </div>

        {deletedNotice && (
          <div
            role="status"
            className="mt-6 rounded-token border border-ok bg-ok-soft p-3 font-code text-xs text-fg"
          >
            {strings.deleteSessionSuccess}
          </div>
        )}

        <p className="mt-6 max-w-2xl rounded-token border border-line bg-surface p-3 text-xs leading-relaxed text-muted sm:text-sm">
          {strings.retentionNotice}
        </p>

        {error && (
          <div className="mt-6 rounded-token border border-danger bg-danger-soft p-4 text-sm text-fg">
            <p>{error}</p>
            <button
              type="button"
              onClick={() => void load()}
              className="tap mt-3 cursor-pointer rounded-token border border-line bg-surface px-3 py-1.5 font-code text-xs text-fg hover:border-accent"
            >
              {strings.retry}
            </button>
          </div>
        )}

        {loading ? (
          <p className="mt-8 font-code text-sm text-muted">{strings.loading}</p>
        ) : (
          <div className="mt-8 grid grid-cols-1 gap-4 md:grid-cols-2">
            {scenarios.map((scenario) => (
              <article
                key={scenario.id}
                className="flex flex-col rounded-token border border-line bg-surface p-5"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span
                    className={`rounded-full border px-2.5 py-0.5 font-code text-xs font-bold ${difficultyClass(scenario.difficulty)}`}
                  >
                    {scenario.difficulty_label}
                  </span>
                  <span className="font-code text-xs text-muted">{scenario.duration}</span>
                </div>

                <h2 className="mt-3 text-xl font-bold text-fg">{scenario.title}</h2>
                <p className="mt-1 font-code text-xs text-accent">{scenario.subtitle}</p>
                <p className="mt-3 flex-1 text-sm leading-relaxed text-muted">
                  {scenario.summary}
                </p>

                <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-line pt-4">
                  <span className="font-code text-xs text-muted">
                    {scenario.round_count} {strings.roundsLabel} · {scenario.decision_count}{" "}
                    {strings.decisionsLabel}
                  </span>
                  <button
                    type="button"
                    disabled={startingId !== null}
                    onClick={() => void handleStart(scenario.id)}
                    className="tap cursor-pointer rounded-token bg-accent px-4 py-2 font-code text-sm font-bold text-on-accent disabled:opacity-50"
                  >
                    {startingId === scenario.id ? strings.starting : strings.startScenario}
                  </button>
                </div>
              </article>
            ))}
          </div>
        )}
      </main>
    </div>
  );
}

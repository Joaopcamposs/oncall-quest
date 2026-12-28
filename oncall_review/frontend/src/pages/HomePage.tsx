// Tela inicial: lista os pull requests disponíveis sem revelar quantidade ou tipo de problema.
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { createSession, fetchScenarios } from "../api/client";
import {
  clearActiveSession,
  loadActiveSession,
  loadFirstResults,
  saveActiveSession,
} from "../lib/storage";
import type { Difficulty, ScenarioSummary } from "../types";
import { strings } from "../strings";

function difficultyClass(difficulty: Difficulty): string {
  switch (difficulty) {
    case "easy":
      return "border-ok text-ok";
    case "medium":
      return "border-warn text-warn";
    case "hard":
      return "border-danger text-danger";
  }
}

/** Rota `/`: escolha do PR e retomada de revisão em andamento. */
export function HomePage() {
  const navigate = useNavigate();
  const location = useLocation();
  const [startingId, setStartingId] = useState<string | null>(null);
  const [startError, setStartError] = useState<string | null>(null);
  const [active, setActive] = useState(() => loadActiveSession());
  const [firstResults] = useState(() => loadFirstResults());
  const sessionDeleted = Boolean(
    (location.state as { sessionDeleted?: boolean } | null)?.sessionDeleted,
  );

  const query = useQuery({
    queryKey: ["scenarios"],
    queryFn: fetchScenarios,
  });

  const handleStart = async (scenario: ScenarioSummary) => {
    setStartError(null);
    setStartingId(scenario.id);
    try {
      const { session_id } = await createSession(scenario.id);
      saveActiveSession({ sessionId: session_id, scenarioTitle: scenario.title });
      navigate(`/sessions/${session_id}`);
    } catch {
      setStartError(strings.errorGeneric);
      setStartingId(null);
    }
  };

  return (
    <div className="mx-auto max-w-5xl space-y-6 p-4 sm:p-8">
      <div className="space-y-2">
        <a href="/" className="tap inline-flex items-center font-code text-xs text-accent hover:underline sm:hidden">
          ← {strings.allGames}
        </a>
        <h1 className="text-2xl font-bold text-fg sm:text-3xl">{strings.title}</h1>
        <p className="max-w-2xl text-sm leading-relaxed text-muted sm:text-base">{strings.intro}</p>
      </div>

      {sessionDeleted && (
        <p
          role="status"
          className="rounded-token border border-ok bg-ok-soft p-3 text-sm font-medium text-ok"
        >
          {strings.deleteSession.deletedStatus}
        </p>
      )}

      <p className="rounded-token border border-line bg-surface px-4 py-3 text-xs leading-relaxed text-muted sm:text-sm">
        {strings.privacyNotice}
      </p>

      {active && (
        <section className="flex flex-wrap items-center justify-between gap-3 rounded-token border border-accent bg-accent-soft p-4">
          <div className="min-w-0">
            <p className="font-code text-xs font-bold text-accent">{strings.resumeBannerTitle}</p>
            <p className="mt-0.5 truncate text-sm text-fg">{active.scenarioTitle}</p>
          </div>
          <div className="flex items-center gap-2">
            <Link
              to={`/sessions/${active.sessionId}`}
              className="tap inline-flex items-center rounded-token bg-accent px-3 py-2 font-code text-xs font-bold text-on-accent"
            >
              {strings.resumeBannerCta}
            </Link>
            <button
              type="button"
              onClick={() => {
                clearActiveSession(active.sessionId);
                setActive(null);
              }}
              className="tap rounded-token border border-line bg-surface px-3 py-2 font-code text-xs text-muted hover:text-fg"
            >
              {strings.resumeBannerDismiss}
            </button>
          </div>
        </section>
      )}

      {startError && (
        <p role="alert" className="rounded-token border border-danger bg-danger-soft p-3 text-sm text-danger">
          {startError}
        </p>
      )}

      {query.isLoading && (
        <p className="py-8 font-code text-sm text-muted">{strings.loadingPrs}</p>
      )}

      {query.isError && (
        <div className="space-y-3 rounded-token border border-danger bg-danger-soft p-4">
          <p className="text-sm text-danger">{strings.errorGeneric}</p>
          <button
            type="button"
            onClick={() => query.refetch()}
            className="tap rounded-token border border-line bg-surface px-3 py-2 font-code text-xs"
          >
            {strings.retry}
          </button>
        </div>
      )}

      {query.data && query.data.length === 0 && (
        <p className="rounded-token border border-dashed border-line p-6 text-sm text-muted">
          {strings.emptyScenarios}
        </p>
      )}

      {query.data && query.data.length > 0 && (
        <section className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {query.data.map((scenario) => {
            const first = firstResults[scenario.id];
            const refCount = Math.max(0, scenario.total_files - scenario.changed_files);
            return (
              <article
                key={scenario.id}
                className="flex flex-col justify-between rounded-token border border-line bg-surface p-5 shadow-token"
              >
                <div>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span
                      className={`inline-flex rounded-full border px-2 py-0.5 font-code text-[11px] font-bold ${difficultyClass(scenario.difficulty)}`}
                    >
                      {strings.difficulty[scenario.difficulty]}
                    </span>
                    <span className="font-code text-xs text-muted">
                      PR #{scenario.pr_number} · {scenario.estimated_minutes} {strings.minutesSuffix}
                    </span>
                  </div>
                  <h2 className="mt-3 text-sm font-bold leading-snug text-fg">{scenario.title}</h2>
                  <p className="mt-2 text-xs leading-relaxed text-muted">{scenario.summary}</p>
                </div>

                <div className="mt-4 space-y-3 border-t border-line pt-3">
                  <div className="flex flex-wrap items-center justify-between gap-2 font-code text-[11px] text-muted">
                    <span>
                      <span className="text-ok">+{scenario.additions}</span>{" "}
                      <span className="text-danger">-{scenario.deletions}</span>
                    </span>
                    <span>
                      {scenario.changed_files} {strings.changedSuffix}
                      {refCount > 0 ? ` · ${refCount} ${strings.referenceSuffix}` : ""}
                    </span>
                  </div>
                  {first && (
                    <p className="font-code text-[11px] font-medium text-accent">
                      {strings.firstReviewLabel(first.score, first.grade)}
                    </p>
                  )}
                  <button
                    type="button"
                    disabled={startingId !== null}
                    onClick={() => handleStart(scenario)}
                    className="tap w-full rounded-token bg-accent px-4 py-2.5 font-code text-xs font-bold text-on-accent hover:opacity-95 disabled:opacity-60"
                  >
                    {startingId === scenario.id ? strings.starting : strings.startReview}
                  </button>
                </div>
              </article>
            );
          })}
        </section>
      )}

      <section className="rounded-token border border-line bg-surface p-5">
        <h2 className="text-sm font-bold text-accent">{strings.howItWorks.title}</h2>
        <ol className="mt-3 list-decimal space-y-1.5 pl-5 text-xs leading-relaxed text-muted sm:text-sm">
          <li>{strings.howItWorks.step1}</li>
          <li>{strings.howItWorks.step2}</li>
          <li>{strings.howItWorks.step3}</li>
        </ol>
      </section>
    </div>
  );
}

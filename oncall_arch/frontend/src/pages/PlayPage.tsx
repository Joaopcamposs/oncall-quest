// Mesa de controle da partida: diagrama, requisitos, comparação de opções, orçamento e resultados.
import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams } from "react-router-dom";
import { fetchQuote, fetchSession, submitRound } from "../api/client";
import { AppHeader } from "../components/AppHeader";
import { ArchitectureDiagram } from "../components/ArchitectureDiagram";
import { DecisionPanel } from "../components/DecisionPanel";
import { FinalSummaryPanel } from "../components/FinalSummaryPanel";
import { GlossaryDrawer } from "../components/GlossaryDrawer";
import { QuoteBar } from "../components/QuoteBar";
import { RoundResultPanel } from "../components/RoundResultPanel";
import { formatCurrency, formatCurrencyDelta, formatMs, formatPercent, formatRps } from "../lib/format";
import { strings } from "../strings";
import type { QuoteResponse, RoundSimulation, SessionState, TradeoffResult } from "../types";

/** Rota `/play/:sessionId`. */
export function PlayPage() {
  const { sessionId } = useParams<{ sessionId: string }>();
  const [session, setSession] = useState<SessionState | null>(null);
  const [draft, setDraft] = useState<Record<string, string>>({});
  const [quote, setQuote] = useState<QuoteResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [glossaryOpen, setGlossaryOpen] = useState(false);
  const [showSituation, setShowSituation] = useState(true);
  const [pendingResult, setPendingResult] = useState<{
    result: RoundSimulation;
    tradeoff: TradeoffResult;
    nextSession: SessionState;
  } | null>(null);

  const loadSession = useCallback(() => {
    if (!sessionId) return;
    setLoading(true);
    setError(null);
    void fetchSession(sessionId)
      .then((data) => {
        setSession(data);
        setDraft(data.current_choices);
        setShowSituation(data.history.length === 0 && !data.finished);
        setPendingResult(null);
      })
      .catch(() => {
        setError(strings.loadingSessionError);
      })
      .finally(() => {
        setLoading(false);
      });
  }, [sessionId]);

  useEffect(() => {
    if (!sessionId) return;
    let cancelled = false;
    fetchSession(sessionId)
      .then((data) => {
        if (cancelled) return;
        setSession(data);
        setDraft(data.current_choices);
        setShowSituation(data.history.length === 0 && !data.finished);
        setPendingResult(null);
      })
      .catch(() => {
        if (!cancelled) setError(strings.loadingSessionError);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [sessionId]);

  // Atualiza custo e esforço em tempo real via POST /quote (sem devolver tempo/disponibilidade).
  useEffect(() => {
    if (!sessionId || !session || session.finished || pendingResult) return;
    if (Object.keys(draft).length !== session.decisions.length) return;
    let cancelled = false;
    const timer = window.setTimeout(() => {
      void fetchQuote(sessionId, draft)
        .then((q) => {
          if (!cancelled) setQuote(q);
        })
        .catch(() => {
          // Mantém última cotação visível em erro momentâneo de rede.
        });
    }, 60);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [sessionId, session, draft, pendingResult]);

  const hasChanges = useMemo(() => {
    if (!session) return false;
    return session.decisions.some(
      (dec) => (draft[dec.id] ?? dec.current_option_id) !== dec.current_option_id,
    );
  }, [session, draft]);

  function handleSelect(decisionId: string, optionId: string) {
    setDraft((prev) => ({ ...prev, [decisionId]: optionId }));
  }

  function handleReset() {
    if (!session) return;
    setDraft(session.current_choices);
  }

  async function handleSubmit() {
    if (!sessionId || !session?.current_round) return;
    setSubmitting(true);
    setError(null);
    try {
      const resp = await submitRound(sessionId, session.current_round.number, draft);
      setPendingResult({
        result: resp.result,
        tradeoff: resp.tradeoff,
        nextSession: resp.session,
      });
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (err) {
      setError(err instanceof Error ? err.message : strings.loadingSessionError);
    } finally {
      setSubmitting(false);
    }
  }

  function handleContinueAfterResult() {
    if (!pendingResult) return;
    const next = pendingResult.nextSession;
    setSession(next);
    setDraft(next.current_choices);
    setQuote(null);
    setPendingResult(null);
    setShowSituation(false);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  if (loading) {
    return (
      <div className="min-h-screen bg-app text-fg">
        <AppHeader backTo="/" backLabel={strings.backToStart} />
        <main className="mx-auto max-w-5xl p-6">
          <p className="font-code text-sm text-muted">{strings.loading}</p>
        </main>
      </div>
    );
  }

  if (!session) {
    return (
      <div className="min-h-screen bg-app text-fg">
        <AppHeader backTo="/" backLabel={strings.backToStart} />
        <main className="mx-auto max-w-3xl p-6">
          <div className="rounded-token border border-danger bg-danger-soft p-4 text-sm">
            <p>{error ?? strings.loadingSessionError}</p>
            <button
              type="button"
              onClick={() => void loadSession()}
              className="tap mt-3 cursor-pointer rounded-token border border-line bg-surface px-3 py-1.5 font-code text-xs text-fg"
            >
              {strings.retry}
            </button>
          </div>
        </main>
      </div>
    );
  }

  const headerSubtitle = session.finished
    ? `${session.scenario_title} · ${strings.finalTitle}`
    : `${session.scenario_title} · ${strings.roundLabel} ${session.current_round_number}/${session.total_rounds}`;

  return (
    <div className="min-h-screen bg-app text-fg">
      <AppHeader
        subtitle={headerSubtitle}
        backTo="/"
        backLabel={strings.backToStart}
        onOpenGlossary={() => setGlossaryOpen(true)}
      />

      <main className="mx-auto max-w-7xl space-y-4 px-3 py-4 sm:px-4 sm:py-5">
        {error && (
          <div className="rounded-token border border-danger bg-danger-soft p-3 text-sm text-fg">
            {error}
          </div>
        )}

        {/* Tela de resultado logo após colocar a rodada no ar */}
        {pendingResult ? (
          <>
            <ArchitectureDiagram
              components={session.components}
              flows={session.flows}
              decisions={session.decisions}
              draftChoices={draft}
              simulation={pendingResult.result}
            />
            <RoundResultPanel
              result={pendingResult.result}
              tradeoff={pendingResult.tradeoff}
              currency={session.currency}
              isLastRound={pendingResult.nextSession.finished}
              onContinue={handleContinueAfterResult}
            />
          </>
        ) : session.finished && session.final_summary ? (
          <FinalSummaryPanel
            summary={session.final_summary}
            history={session.history}
            decisions={session.decisions}
            currency={session.currency}
          />
        ) : session.current_round ? (
          <div className="space-y-4">
            {/* Cabeçalho da rodada e resumo do cenário */}
            <section className="rounded-token border border-line bg-surface p-4">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <div className="flex flex-wrap items-center gap-2 font-code text-xs text-accent">
                    <span>
                      {strings.roundLabel} {session.current_round.number} / {session.total_rounds}
                    </span>
                    <span className="text-muted">·</span>
                    <span className="text-muted">{session.scenario_title}</span>
                  </div>
                  <h1 className="mt-1 text-xl font-bold text-fg sm:text-2xl">
                    {session.current_round.title}
                  </h1>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <span className="rounded-full border border-line bg-surface-2 px-2.5 py-1 font-code text-xs text-fg">
                    {strings.cashBalance}:{" "}
                    <strong
                      className={
                        session.cash_balance < 0
                          ? "text-danger"
                          : session.cash_balance > 0
                            ? "text-ok"
                            : "text-fg"
                      }
                    >
                      {formatCurrencyDelta(session.cash_balance, session.currency)}
                    </strong>
                  </span>
                  <button
                    type="button"
                    onClick={() => setShowSituation((v) => !v)}
                    className="tap cursor-pointer rounded-token border border-line bg-surface-2 px-2.5 py-1 font-code text-xs text-muted hover:border-accent hover:text-fg"
                  >
                    {showSituation ? "Ocultar contexto" : strings.situationTitle}
                  </button>
                </div>
              </div>

              {showSituation && (
                <p className="mt-3 border-l-2 border-accent pl-3 text-xs leading-relaxed text-muted sm:text-sm">
                  {session.situation}
                </p>
              )}

              <p className="mt-3 text-sm leading-relaxed text-fg">
                {session.current_round.briefing}
              </p>

              {/* Avisos de contratos que venceram e voltaram a preço por uso */}
              {session.expired_notices.length > 0 && (
                <div className="mt-3 rounded-token border border-warn bg-warn-soft p-3 text-xs text-fg">
                  <p className="font-code font-bold text-warn">{strings.expiredContractsTitle}</p>
                  <ul className="mt-1 list-disc space-y-1 pl-4">
                    {session.expired_notices.map((notice) => (
                      <li key={notice}>{notice}</li>
                    ))}
                  </ul>
                </div>
              )}

              {/* Carga, regiões e metas */}
              <div className="mt-4 grid grid-cols-1 gap-4 border-t border-line pt-4 lg:grid-cols-2">
                <div>
                  <h2 className="font-code text-xs font-bold text-accent">
                    {strings.trafficTitle}
                  </h2>
                  <div className="mt-2 flex flex-wrap gap-2">
                    {session.flows.map((flow) => (
                      <div
                        key={flow.id}
                        className="rounded-token border border-line bg-bg px-3 py-2"
                      >
                        <div className="text-[11px] text-muted">{flow.label}</div>
                        <div className="font-code text-sm font-bold text-fg">
                          {formatRps(session.current_round!.flows_rps[flow.id] ?? 0)}
                        </div>
                      </div>
                    ))}
                    <div className="rounded-token border border-line bg-bg px-3 py-2">
                      <div className="text-[11px] text-muted">{strings.dataLevelLabel}</div>
                      <div className="font-code text-sm font-bold text-fg">
                        nível {session.current_round.data_level}
                      </div>
                    </div>
                  </div>
                  <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 font-code text-xs text-muted">
                    {session.current_round.regions.map((reg) => (
                      <span key={reg.region_id}>
                        {reg.region_label}: {formatPercent(reg.traffic_share, 0)} (distância base{" "}
                        {formatMs(reg.rtt_ms)})
                      </span>
                    ))}
                  </div>
                  <p className="mt-2 font-code text-xs text-muted">
                    {strings.baseBudget}:{" "}
                    <strong className="text-fg">
                      {formatCurrency(session.current_round.budget_monthly, session.currency)}
                    </strong>{" "}
                    {session.current_round.applied_cash >= 0 ? "+" : "−"} saldo usado{" "}
                    <strong className="text-fg">
                      {formatCurrency(Math.abs(session.current_round.applied_cash), session.currency)}
                    </strong>{" "}
                    (teto {Math.round(session.current_round.cash_carryover_cap_ratio * 100)}%) ={" "}
                    <strong className="text-accent">
                      {formatCurrency(session.current_round.effective_budget, session.currency)}
                    </strong>
                  </p>
                </div>

                <div>
                  <h2 className="font-code text-xs font-bold text-accent">
                    {strings.requirementsTitle}
                  </h2>
                  <div className="mt-2 overflow-x-auto">
                    <table className="w-full min-w-[300px] border-collapse text-left text-xs">
                      <thead>
                        <tr className="border-b border-line font-code text-muted">
                          <th className="py-1 pr-2">Requisito</th>
                          <th className="py-1 pr-2">{strings.requirementTarget}</th>
                          <th className="py-1 pr-2">{strings.requirementZeroAt}</th>
                          <th className="py-1 text-right">{strings.requirementWeight}</th>
                        </tr>
                      </thead>
                      <tbody>
                        {session.current_round.requirements.map((req) => (
                          <tr key={req.id} className="border-b border-line last:border-b-0">
                            <td className="py-1.5 pr-2 text-fg">
                              <div>
                                {req.label}
                                {req.eliminatory_cap !== null && (
                                  <span className="ml-1.5 rounded-full border border-danger bg-danger-soft px-1.5 py-0.5 font-code text-[10px] text-danger">
                                    {strings.eliminatoryBadge}
                                  </span>
                                )}
                              </div>
                              {req.eliminatory_note && (
                                <div className="text-[11px] text-muted">{req.eliminatory_note}</div>
                              )}
                            </td>
                            <td className="py-1.5 pr-2 font-code whitespace-nowrap text-fg">
                              {req.target_display}
                            </td>
                            <td className="py-1.5 pr-2 font-code whitespace-nowrap text-muted">
                              {req.kind === "boolean_tag" ? "—" : req.zero_at_display}
                            </td>
                            <td className="py-1.5 text-right font-code font-bold text-accent">
                              {req.weight}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              </div>
            </section>

            {/* Diagrama reativo */}
            <ArchitectureDiagram
              components={session.components}
              flows={session.flows}
              decisions={session.decisions}
              draftChoices={draft}
            />

            {/* Prévia ao vivo de carga, capacidade e uso (u) — sem tempo, disp. nem nota */}
            {quote && quote.stage_loads.length > 0 && (
              <section
                aria-label={strings.liveLoadTitle}
                className="rounded-token border border-line bg-surface p-3 sm:p-4"
              >
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <h2 className="text-sm font-bold text-fg">{strings.liveLoadTitle}</h2>
                  <p className="text-xs text-muted">{strings.liveLoadNote}</p>
                </div>
                <div className="mt-3 grid grid-cols-1 gap-4 md:grid-cols-2">
                  {session.flows.map((flow) => {
                    const rows = quote.stage_loads.filter((sl) => sl.flow_id === flow.id);
                    return (
                      <div key={flow.id} className="overflow-x-auto">
                        <h3 className="mb-1.5 font-code text-xs font-bold text-accent">
                          {flow.label}
                        </h3>
                        <table className="w-full min-w-[260px] border-collapse text-left font-code text-xs">
                          <thead>
                            <tr className="border-b border-line text-muted">
                              <th className="py-1 pr-2">{strings.stageColumn}</th>
                              <th className="py-1 pr-2">{strings.loadColumn}</th>
                              <th className="py-1 pr-2">{strings.capColumn}</th>
                              <th className="py-1 text-right">{strings.utilColumn}</th>
                            </tr>
                          </thead>
                          <tbody>
                            {rows.map((row) => (
                              <tr key={`${row.flow_id}-${row.component_id}`} className="border-b border-line last:border-b-0">
                                <td className="py-1 pr-2 font-ui text-fg">{row.component_label}</td>
                                <td className="py-1 pr-2 text-muted">{formatRps(row.load_in_rps)}</td>
                                <td className="py-1 pr-2 text-muted">
                                  {row.passthrough
                                    ? "—"
                                    : row.capacity_rps === null
                                      ? strings.unlimited
                                      : formatRps(row.capacity_rps)}
                                </td>
                                <td
                                  className={`py-1 text-right font-bold ${
                                    row.saturated ? "text-danger" : "text-fg"
                                  }`}
                                >
                                  {row.passthrough || row.capacity_rps === null
                                    ? "—"
                                    : row.saturated
                                      ? `${formatPercent(row.utilization, 0)} (sat.)`
                                      : formatPercent(row.utilization, 0)}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    );
                  })}
                </div>
              </section>
            )}

            {/* Mesa de controle: decisões + barra fixa de orçamento */}
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,1fr)_300px] lg:items-start">
              <DecisionPanel
                decisions={session.decisions}
                flows={session.flows}
                regions={session.regions}
                draftChoices={draft}
                currency={session.currency}
                currentRoundNumber={session.current_round.number}
                dataLevel={session.current_round.data_level}
                onSelect={handleSelect}
              />

              <div className="lg:sticky lg:top-4">
                <QuoteBar
                  quote={quote}
                  currency={session.currency}
                  hasChanges={hasChanges}
                  submitting={submitting}
                  onReset={handleReset}
                  onSubmit={() => void handleSubmit()}
                />
              </div>
            </div>

            {/* Histórico compacto de rodadas anteriores */}
            {session.history.length > 0 && (
              <section className="rounded-token border border-line bg-surface p-4">
                <h2 className="text-sm font-bold text-fg">{strings.historyTitle}</h2>
                <div className="mt-2 overflow-x-auto">
                  <table className="w-full min-w-[420px] border-collapse text-left font-code text-xs">
                    <thead>
                      <tr className="border-b border-line text-muted">
                        <th className="py-1.5 pr-3">Rodada</th>
                        <th className="py-1.5 pr-3">Custo</th>
                        <th className="py-1.5 pr-3">Saldo após</th>
                        <th className="py-1.5 pr-3">Esforço</th>
                        <th className="py-1.5 text-right">Nota</th>
                      </tr>
                    </thead>
                    <tbody>
                      {session.history.map((entry) => (
                        <tr key={entry.round_number} className="border-b border-line last:border-b-0">
                          <td className="py-1.5 pr-3 font-ui text-fg">
                            R{entry.round_number} — {entry.result.round_title}
                          </td>
                          <td className="py-1.5 pr-3 text-fg">
                            {formatCurrency(entry.result.monthly_cost, session.currency)}
                          </td>
                          <td className="py-1.5 pr-3 text-muted">
                            {formatCurrencyDelta(entry.result.cash_balance_after, session.currency)}
                          </td>
                          <td className="py-1.5 pr-3 text-muted">
                            {entry.result.effort_used}/{entry.result.effort_limit}
                          </td>
                          <td className="py-1.5 text-right font-bold text-accent">
                            {entry.result.grade} · {entry.result.score.toFixed(1).replace(".", ",")}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            )}
          </div>
        ) : null}
      </main>

      <GlossaryDrawer
        open={glossaryOpen}
        entries={session.glossary}
        onClose={() => setGlossaryOpen(false)}
      />
    </div>
  );
}

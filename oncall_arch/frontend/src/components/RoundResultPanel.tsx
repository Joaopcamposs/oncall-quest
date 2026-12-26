// Exibição do resultado da rodada, gargalo, contas por etapa e comparação com vizinha.
import {
  formatAvailability,
  formatCurrency,
  formatCurrencyDelta,
  formatErrorRate,
  formatMs,
  formatPercent,
  formatRps,
  formatScore,
} from "../lib/format";
import { strings } from "../strings";
import type { Grade, RequirementResult, RoundSimulation, TradeoffResult } from "../types";

interface RoundResultPanelProps {
  result: RoundSimulation;
  tradeoff: TradeoffResult;
  currency: string;
  isLastRound: boolean;
  onContinue: () => void;
}

function gradeBadgeClass(grade: Grade): string {
  switch (grade) {
    case "S":
    case "A":
      return "border-ok bg-ok-soft text-ok";
    case "B":
      return "border-warn bg-warn-soft text-warn";
    case "C":
      return "border-danger bg-danger-soft text-danger";
  }
}

function requirementStatus(req: RequirementResult): { label: string; className: string } {
  if (req.met) return { label: strings.metLabel, className: "border-ok bg-ok-soft text-ok" };
  if (req.ratio > 0) return { label: strings.partialLabel, className: "border-warn bg-warn-soft text-warn" };
  return { label: strings.missedLabel, className: "border-danger bg-danger-soft text-danger" };
}

/** Painel exibido após colocar a rodada no ar. */
export function RoundResultPanel({
  result,
  tradeoff,
  currency,
  isLastRound,
  onContinue,
}: RoundResultPanelProps) {
  return (
    <div className="space-y-4">
      {/* Placar principal */}
      <section className="rounded-token border border-line bg-surface p-4">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <p className="font-code text-xs text-muted">
              {strings.roundLabel} {result.round_number} — {result.round_title}
            </p>
            <h2 className="mt-1 text-xl font-bold text-fg">{strings.resultTitle}</h2>
          </div>

          <div className="flex items-center gap-3">
            <div className={`rounded-token border px-3.5 py-2 text-center font-code ${gradeBadgeClass(result.grade)}`}>
              <div className="text-[11px]">{strings.gradeLabel}</div>
              <div className="text-2xl font-bold leading-none">{result.grade}</div>
            </div>
            <div className="font-code">
              <div className="text-2xl font-bold text-fg">{formatScore(result.score)}</div>
              <div className="text-xs text-muted">de 100 pts</div>
            </div>
          </div>
        </div>

        {result.capped_by && (
          <p className="mt-3 rounded-token border border-danger bg-danger-soft px-3 py-2 font-code text-xs text-danger">
            {strings.cappedNotice}: <strong>{result.capped_by}</strong> (pontuação somada era{" "}
            {formatScore(result.raw_score)} → limitada a {formatScore(result.score)}).
          </p>
        )}

        <dl className="mt-4 grid grid-cols-2 gap-3 border-t border-line pt-3 text-xs sm:grid-cols-4">
          <div>
            <dt className="text-muted">{strings.monthlyCost}</dt>
            <dd className="mt-0.5 font-code text-sm font-bold text-fg">
              {formatCurrency(result.monthly_cost, currency)}
            </dd>
            {result.committed_floor > result.calculated_cost && (
              <dd className="font-code text-[11px] text-warn">
                piso {formatCurrency(result.committed_floor, currency)}
              </dd>
            )}
          </div>
          <div>
            <dt className="text-muted">{strings.cashBalance}</dt>
            <dd className={`mt-0.5 font-code text-sm font-bold ${result.cash_balance_after < 0 ? "text-danger" : result.cash_balance_after > 0 ? "text-ok" : "text-fg"}`}>
              {formatCurrencyDelta(result.cash_balance_after, currency)}
            </dd>
          </div>
          <div>
            <dt className="text-muted">{strings.effectiveAvailLabel}</dt>
            <dd className="mt-0.5 font-code text-sm font-bold text-fg">
              {formatAvailability(result.effective_availability)}
            </dd>
          </div>
          <div>
            <dt className="text-muted">{strings.saturationFailLabel}</dt>
            <dd className={`mt-0.5 font-code text-sm font-bold ${result.saturation_error_rate > 0 ? "text-danger" : "text-ok"}`}>
              {formatErrorRate(result.saturation_error_rate)}
            </dd>
          </div>
        </dl>
      </section>

      {/* O que passou batido (números exatos do motor) */}
      <section className="rounded-token border border-accent bg-accent-soft p-4">
        <h3 className="text-sm font-bold text-accent">{strings.tradeoffTitle}</h3>
        <p className="mt-1 font-code text-sm font-bold text-fg">{tradeoff.headline}</p>
        <p className="mt-1.5 text-sm text-fg">
          {tradeoff.available ? tradeoff.summary : strings.tradeoffNoBetter}
        </p>
        {tradeoff.available && tradeoff.editorial_comment && (
          <p className="mt-2 border-l-2 border-accent pl-3 text-xs text-muted">
            {tradeoff.editorial_comment}
          </p>
        )}
        {tradeoff.available && (
          <dl className="mt-3 grid grid-cols-2 gap-2 border-t border-line pt-2.5 font-code text-xs sm:grid-cols-4">
            {tradeoff.cost_delta !== null && (
              <div>
                <dt className="text-muted">Diferença de custo</dt>
                <dd className="font-bold text-fg">{formatCurrencyDelta(tradeoff.cost_delta, currency)}</dd>
              </div>
            )}
            {tradeoff.latency_from_ms !== null && tradeoff.latency_to_ms !== null && (
              <div>
                <dt className="text-muted">{tradeoff.latency_flow_label ?? "Tempo"}</dt>
                <dd className="font-bold text-fg">
                  {formatMs(tradeoff.latency_from_ms)} → {formatMs(tradeoff.latency_to_ms)}
                </dd>
              </div>
            )}
            {tradeoff.availability_from !== null && tradeoff.availability_to !== null && (
              <div>
                <dt className="text-muted">Disponibilidade</dt>
                <dd className="font-bold text-fg">
                  {formatAvailability(tradeoff.availability_from)} → {formatAvailability(tradeoff.availability_to)}
                </dd>
              </div>
            )}
            {tradeoff.contract_rounds !== null && tradeoff.contract_rounds > 1 ? (
              <div>
                <dt className="text-muted">Fidelidade</dt>
                <dd className="font-bold text-warn">
                  {tradeoff.contract_rounds} rod.
                  {tradeoff.contract_floor !== null
                    ? ` (piso ${formatCurrency(tradeoff.contract_floor, currency)})`
                    : ""}
                </dd>
              </div>
            ) : tradeoff.effort_used !== null ? (
              <div>
                <dt className="text-muted">Esforço da alternativa</dt>
                <dd className="font-bold text-fg">
                  {tradeoff.effort_used} / {result.effort_limit}
                </dd>
              </div>
            ) : null}
          </dl>
        )}
      </section>

      {/* Requisitos avaliados */}
      <section className="rounded-token border border-line bg-surface p-4">
        <h3 className="text-sm font-bold text-fg">{strings.requirementsTitle}</h3>
        {/* Celular: lista empilhada sem rolagem lateral */}
        <ul className="mt-3 divide-y divide-[var(--color-border)] sm:hidden">
          {result.requirements.map((req) => {
            const st = requirementStatus(req);
            return (
              <li key={req.id} className="py-2.5 first:pt-0 last:pb-0">
                <div className="flex items-start justify-between gap-2">
                  <span className="text-sm font-medium text-fg">
                    {req.label}
                    {req.eliminatory_cap !== null && (
                      <span className="ml-1.5 rounded-full border border-danger bg-danger-soft px-1.5 py-0.5 font-code text-[10px] text-danger">
                        {strings.eliminatoryBadge}
                      </span>
                    )}
                  </span>
                  <span className={`shrink-0 rounded-full border px-2 py-0.5 font-code text-[11px] ${st.className}`}>
                    {st.label}
                  </span>
                </div>
                <div className="mt-1 flex flex-wrap items-center justify-between gap-2 font-code text-xs">
                  <span className="text-muted">
                    {strings.requirementTarget}: {req.target_display} ·{" "}
                    <strong className="text-fg">{req.actual_display}</strong>
                  </span>
                  <span className="font-bold text-accent">
                    {formatScore(req.earned_points)} / {req.weight}
                  </span>
                </div>
              </li>
            );
          })}
        </ul>
        {/* Desktop/tablet: tabela alinhada */}
        <div className="mt-3 hidden overflow-x-auto sm:block">
          <table className="w-full min-w-[520px] border-collapse text-left text-xs sm:text-sm">
            <thead>
              <tr className="border-b border-line font-code text-xs text-muted">
                <th className="py-2 pr-3">Requisito</th>
                <th className="py-2 pr-3">{strings.requirementTarget}</th>
                <th className="py-2 pr-3">{strings.requirementActual}</th>
                <th className="py-2 pr-3">{strings.requirementStatus}</th>
                <th className="py-2 text-right">{strings.requirementPoints}</th>
              </tr>
            </thead>
            <tbody>
              {result.requirements.map((req) => {
                const st = requirementStatus(req);
                return (
                  <tr key={req.id} className="border-b border-line last:border-b-0">
                    <td className="py-2.5 pr-3">
                      <div className="font-medium text-fg">
                        {req.label}
                        {req.eliminatory_cap !== null && (
                          <span className="ml-1.5 rounded-full border border-danger bg-danger-soft px-1.5 py-0.5 font-code text-[10px] text-danger">
                            {strings.eliminatoryBadge}
                          </span>
                        )}
                      </div>
                      {req.description && <div className="text-xs text-muted">{req.description}</div>}
                    </td>
                    <td className="py-2.5 pr-3 font-code text-xs whitespace-nowrap text-muted">
                      {req.target_display}
                    </td>
                    <td className="py-2.5 pr-3 font-code text-xs font-bold whitespace-nowrap text-fg">
                      {req.actual_display}
                    </td>
                    <td className="py-2.5 pr-3 whitespace-nowrap">
                      <span className={`rounded-full border px-2 py-0.5 font-code text-[11px] ${st.className}`}>
                        {st.label}
                      </span>
                    </td>
                    <td className="py-2.5 text-right font-code text-xs whitespace-nowrap text-fg">
                      {formatScore(req.earned_points)} / {req.weight}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      {/* Gargalo e tabela por etapa */}
      <section className="rounded-token border border-line bg-surface p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-bold text-fg">{strings.stageBreakdownTitle}</h3>
          {result.bottleneck && (
            <span
              className={`rounded-full border px-2.5 py-0.5 font-code text-xs ${
                result.bottleneck.saturated
                  ? "border-danger bg-danger-soft text-danger"
                  : "border-warn bg-warn-soft text-warn"
              }`}
            >
              {strings.bottleneckTitle}: {result.bottleneck.component_label} ({result.bottleneck.flow_label.split(" ")[0]},{" "}
              {result.bottleneck.saturated
                ? strings.bottleneckSaturated
                : `u=${formatPercent(result.bottleneck.utilization, 0)}`}
              )
            </span>
          )}
        </div>

        <div className="mt-3 space-y-4">
          {Object.values(result.flows).map((flow) => (
            <div key={flow.flow_id}>
              <div className="mb-1.5 flex flex-wrap items-baseline justify-between gap-2 text-xs">
                <span className="font-code font-bold text-accent">{flow.flow_label}</span>
                <span className="font-code text-muted">
                  {strings.weightedAvgLabel}: <strong className="text-fg">{formatMs(flow.weighted_latency_ms)}</strong>
                  {" · "}
                  Falhas: <strong className={flow.dropped_rps > 0 ? "text-danger" : "text-ok"}>{formatRps(flow.dropped_rps)}</strong>
                </span>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full min-w-[540px] border-collapse text-left font-code text-xs">
                  <thead>
                    <tr className="border-b border-line text-muted">
                      <th className="py-1.5 pr-2">{strings.stageColumn}</th>
                      <th className="py-1.5 pr-2">{strings.loadColumn}</th>
                      <th className="py-1.5 pr-2">{strings.capColumn}</th>
                      <th className="py-1.5 pr-2">{strings.utilColumn}</th>
                      <th className="py-1.5 pr-2">{strings.timeColumn}</th>
                      <th className="py-1.5 pr-2">{strings.droppedColumn}</th>
                      <th className="py-1.5 text-right">{strings.availColumn}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {flow.stages.map((st) => (
                      <tr key={st.component_id} className="border-b border-line last:border-b-0">
                        <td className="py-1.5 pr-2 font-ui text-fg">{st.component_label}</td>
                        <td className="py-1.5 pr-2 text-muted">{formatRps(st.load_in_rps)}</td>
                        <td className="py-1.5 pr-2 text-muted">
                          {st.passthrough ? "—" : st.capacity_rps === null ? strings.unlimited : formatRps(st.capacity_rps)}
                        </td>
                        <td className={`py-1.5 pr-2 ${st.saturated ? "font-bold text-danger" : "text-fg"}`}>
                          {st.passthrough || st.capacity_rps === null ? "—" : formatPercent(st.utilization, 0)}
                        </td>
                        <td className="py-1.5 pr-2 text-fg">
                          {st.passthrough ? "0 ms" : formatMs(st.stage_latency_ms)}
                        </td>
                        <td className={`py-1.5 pr-2 ${st.dropped_rps > 0 ? "font-bold text-danger" : "text-muted"}`}>
                          {st.dropped_rps > 0 ? formatRps(st.dropped_rps) : "0/s"}
                        </td>
                        <td className="py-1.5 text-right text-muted">
                          {st.passthrough ? "100%" : formatAvailability(st.stage_availability)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="mt-1.5 flex flex-wrap gap-3 font-code text-[11px] text-muted">
                {Object.entries(flow.region_latency_ms).map(([rid, ms]) => (
                  <span key={rid}>
                    {rid.toUpperCase()}: {formatMs(ms)} ({strings.rttLabel} {formatMs(flow.region_rtt_ms[rid] ?? 0)})
                  </span>
                ))}
              </div>
            </div>
          ))}
        </div>
      </section>

      <div className="flex justify-end">
        <button
          type="button"
          onClick={onContinue}
          className="tap cursor-pointer rounded-token bg-accent px-5 py-3 font-code text-sm font-bold text-on-accent"
        >
          {isLastRound ? strings.viewFinal : `${strings.nextRound} →`}
        </button>
      </div>
    </div>
  );
}

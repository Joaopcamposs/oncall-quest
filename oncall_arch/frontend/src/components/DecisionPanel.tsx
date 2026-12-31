// Comparação de opções lado a lado (desktop) e uma decisão por vez (celular).
import { useState } from "react";
import {
  formatAvailability,
  formatCurrency,
  formatCurrencyDelta,
  formatMs,
  formatPercent,
  formatRps,
  stageAvailability,
} from "../lib/format";
import { strings } from "../strings";
import type { DecisionInfo, DecisionOption, FlowInfo, RegionInfo } from "../types";

interface DecisionPanelProps {
  decisions: DecisionInfo[];
  flows: FlowInfo[];
  regions: RegionInfo[];
  draftChoices: Record<string, string>;
  currency: string;
  currentRoundNumber: number;
  dataLevel: number;
  onSelect: (decisionId: string, optionId: string) => void;
}

function optionMetricsLines(
  opt: DecisionOption,
  flows: FlowInfo[],
  regions: RegionInfo[],
): string[] {
  const lines: string[] = [];
  if (opt.cost_multiplier !== 1) {
    const pct = Math.round((1 - opt.cost_multiplier) * 100);
    lines.push(
      `Multiplicador: ${pct > 0 ? `-${pct}%` : `+${Math.abs(pct)}%`} ${strings.discountMultiplierPrefix}`,
    );
  }
  for (const st of opt.stages) {
    if (st.passthrough) {
      lines.push(strings.passthrough);
      continue;
    }
    const servedFlowNames: string[] = [];
    for (const flow of flows) {
      const cap = st.capacity[flow.id];
      const lat = st.base_latency_ms[flow.id];
      const abs = st.absorb_fraction[flow.id];
      const parts: string[] = [];
      if (cap !== undefined) parts.push(`cap. ${formatRps(cap)}`);
      if (lat !== undefined) parts.push(`base ${formatMs(lat)}`);
      if (abs !== undefined && abs > 0) parts.push(`absorve ${Math.round(abs * 100)}%`);
      if (parts.length > 0) {
        const shortName = flow.label.split(" ")[0] ?? flow.label;
        servedFlowNames.push(shortName.toLowerCase());
        lines.push(`${shortName}: ${parts.join(" · ")}`);
      }
    }
    const avail = stageAvailability(st.availability, st.replicas);
    const repLabel =
      st.replicas > 1
        ? ` (${st.replicas} grupos indep. de ${formatPercent(st.availability, 1)})`
        : "";
    lines.push(`Disp. (etapa própria): ${formatAvailability(avail)}${repLabel}`);
    for (const [rid, red] of Object.entries(st.region_rtt_reduction_ms)) {
      const rName = regions.find((r) => r.id === rid)?.label ?? rid;
      const scope = servedFlowNames.length > 0 ? ` (${servedFlowNames.join(", ")})` : "";
      lines.push(`${strings.reducesRttLabel} ${rName}${scope}: -${formatMs(red)}`);
    }
  }
  for (const [rid, red] of Object.entries(opt.region_rtt_reduction_ms)) {
    const rName = regions.find((r) => r.id === rid)?.label ?? rid;
    lines.push(`${strings.reducesRttLabel} ${rName} (todos os fluxos): -${formatMs(red)}`);
  }
  return lines;
}

function DecisionCard({
  decision,
  flows,
  regions,
  selectedId,
  currency,
  currentRoundNumber,
  dataLevel,
  onSelect,
}: {
  decision: DecisionInfo;
  flows: FlowInfo[];
  regions: RegionInfo[];
  selectedId: string;
  currency: string;
  currentRoundNumber: number;
  dataLevel: number;
  onSelect: (decisionId: string, optionId: string) => void;
}) {
  const currentOpt = decision.options.find((o) => o.id === decision.current_option_id);
  const currentCost = currentOpt?.monthly_cost ?? 0;

  return (
    <article className="border-t border-line pt-4 first:border-t-0 first:pt-0">
      <div className="mb-3 flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-base font-bold text-fg">{decision.title}</h3>
            {decision.is_locked && decision.locked_through_round !== null && (
              <span className="rounded-full border border-warn bg-warn-soft px-2 py-0.5 font-code text-xs text-warn">
                {strings.lockedBadge}
                {decision.locked_through_round}
              </span>
            )}
            {selectedId !== decision.current_option_id && (
              <span className="rounded-full border border-accent bg-accent-soft px-2 py-0.5 font-code text-xs text-accent">
                {strings.diagramLegendChanged}
              </span>
            )}
          </div>
          <p className="mt-1 text-xs text-muted sm:text-sm">{decision.description}</p>
        </div>
        {decision.is_locked && decision.locked_through_round !== null && (
          <p className="text-xs text-warn">
            {strings.contractFreeAfter} {decision.locked_through_round + 1}.
          </p>
        )}
      </div>

      {/* Opções lado a lado no desktop/tablet; empilhadas no celular */}
      <div className="grid grid-cols-1 gap-2.5 md:grid-cols-3">
        {decision.options.map((opt) => {
          const isSelected = selectedId === opt.id;
          const isBlocked = (decision.is_locked && !opt.is_current) || opt.exceeds_game_end;
          const costDelta = opt.monthly_cost - currentCost;
          const metrics = optionMetricsLines(opt, flows, regions);
          const lockEnd =
            opt.contract_rounds > 1 && !opt.is_current
              ? currentRoundNumber + opt.contract_rounds - 1
              : null;

          return (
            <button
              key={opt.id}
              type="button"
              disabled={isBlocked}
              aria-pressed={isSelected}
              onClick={() => onSelect(decision.id, opt.id)}
              className={`flex h-full cursor-pointer flex-col rounded-token border p-3 text-left transition-colors disabled:cursor-not-allowed disabled:opacity-50 ${
                isSelected
                  ? "border-accent bg-accent-soft"
                  : "border-line bg-surface hover:border-accent"
              }`}
            >
              <div className="flex w-full items-start justify-between gap-2">
                <span className="font-code text-sm font-bold text-fg">{opt.label}</span>
                <span className="flex shrink-0 flex-wrap justify-end gap-1">
                  {opt.is_current && (
                    <span className="rounded-full border border-line bg-surface-2 px-2 py-0.5 font-code text-[11px] text-muted">
                      {strings.currentBadge}
                    </span>
                  )}
                  {isSelected && !opt.is_current && (
                    <span className="rounded-full border border-accent bg-accent px-2 py-0.5 font-code text-[11px] font-bold text-on-accent">
                      {strings.selectedBadge}
                    </span>
                  )}
                </span>
              </div>

              <p className="mt-1.5 text-xs leading-relaxed text-muted">{opt.summary}</p>

              {/* Custo mensal + diferença */}
              <div className="mt-3 flex flex-wrap items-baseline justify-between gap-1 border-t border-line pt-2 text-xs">
                <span className="font-code text-sm font-bold text-fg">
                  {formatCurrency(opt.monthly_cost, currency)}
                  <span className="ml-0.5 text-[11px] font-normal text-muted">{strings.perMonth}</span>
                </span>
                <span
                  className={`font-code text-xs ${
                    opt.is_current
                      ? "text-muted"
                      : costDelta > 0
                        ? "text-warn"
                        : costDelta < 0
                          ? "text-ok"
                          : "text-muted"
                  }`}
                >
                  {opt.is_current ? strings.sameChoice : formatCurrencyDelta(costDelta, currency)}
                </span>
              </div>

              {/* Esforço de migração ou desligamento */}
              <div className="mt-1.5 flex items-center justify-between gap-2 text-xs">
                <span className="text-muted">{strings.effort}</span>
                <span className="font-code font-bold text-fg">
                  {opt.is_current
                    ? "0"
                    : opt.data_extra_from_current > 0
                      ? `${opt.base_effort_from_current} + ${opt.data_extra_from_current} (${strings.effortDataExtra} n${dataLevel}) = ${opt.total_effort_from_current}`
                      : opt.total_effort_from_current}
                </span>
              </div>
              {!opt.is_current && opt.base_effort_from_current !== opt.effort_to_adopt && (
                <p className="mt-0.5 text-[11px] text-muted">
                  Base de migração a partir da opção atual: {opt.base_effort_from_current} (padrão {opt.effort_to_adopt}).
                </p>
              )}
              {!opt.is_current && opt.remove_reason && (
                <p className="mt-1 text-[11px] text-muted">{opt.remove_reason}</p>
              )}
              {opt.disabled_reason && (
                <p className="mt-2 rounded border border-danger bg-danger-soft px-2 py-1 font-code text-[11px] text-danger">
                  {opt.disabled_reason}
                </p>
              )}

              {/* Aviso antecipado de contrato / fidelidade / piso / base congelada */}
              {opt.contract_rounds > 1 && !opt.exceeds_game_end && !opt.is_current && (
                <div className="mt-2 space-y-0.5 rounded border border-warn bg-warn-soft px-2 py-1.5 font-code text-[11px] text-warn">
                  <p>
                    {strings.contractWarning} {opt.contract_rounds} {strings.roundsWord}
                    {lockEnd !== null ? ` (${strings.contractAppliesNote}${lockEnd})` : ""}
                  </p>
                  {opt.commit_floor_ratio > 0 && <p>{strings.contractFloorNote}</p>}
                  {opt.commit_floor_ratio > 0 && <p>{strings.contractDiscountCapNote}</p>}
                  {opt.auto_revert_to_initial && <p>{strings.contractAutoRevertNote}</p>}
                </div>
              )}

              {/* Números do modelo usados para estimar à mão */}
              <ul className="mt-2.5 space-y-0.5 border-t border-line pt-2 font-code text-[11px] text-muted">
                {metrics.map((line) => (
                  <li key={line}>{line}</li>
                ))}
                {!opt.discountable && opt.monthly_cost > 0 && (
                  <li>{strings.fixedItemNote}</li>
                )}
              </ul>

              {/* Capacidades booleanas */}
              {Object.values(opt.tag_labels).length > 0 && (
                <div className="mt-2 flex flex-wrap gap-1 pt-1">
                  {Object.entries(opt.tag_labels).map(([tag, label]) => (
                    <span
                      key={tag}
                      className="rounded-full border border-line bg-surface-2 px-2 py-0.5 text-[11px] text-fg"
                    >
                      {label}
                    </span>
                  ))}
                </div>
              )}
            </button>
          );
        })}
      </div>
    </article>
  );
}

/** Painel de decisões com visão completa no desktop e navegação passo a passo no celular. */
export function DecisionPanel({
  decisions,
  flows,
  regions,
  draftChoices,
  currency,
  currentRoundNumber,
  dataLevel,
  onSelect,
}: DecisionPanelProps) {
  const [mobileIndex, setMobileIndex] = useState(0);
  const safeIndex = Math.min(mobileIndex, Math.max(0, decisions.length - 1));
  const activeDecision = decisions[safeIndex];

  return (
    <section aria-label={strings.decisionsTitle} className="rounded-token border border-line bg-surface p-3 sm:p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-sm font-bold text-fg">{strings.decisionsTitle}</h2>
        <span className="text-xs text-muted">
          {decisions.filter((d) => (draftChoices[d.id] ?? d.current_option_id) !== d.current_option_id).length}{" "}
          de {decisions.length} alteradas
        </span>
      </div>

      {/* Desktop: todas as decisões visíveis para comparar rápido */}
      <div className="hidden space-y-6 md:block">
        {decisions.map((decision) => (
          <DecisionCard
            key={decision.id}
            decision={decision}
            flows={flows}
            regions={regions}
            selectedId={draftChoices[decision.id] ?? decision.current_option_id}
            currency={currency}
            currentRoundNumber={currentRoundNumber}
            dataLevel={dataLevel}
            onSelect={onSelect}
          />
        ))}
      </div>

      {/* Celular: uma decisão por vez com abas e Anterior/Próxima */}
      {activeDecision && (
        <div className="md:hidden">
          <div className="mb-3 flex gap-1.5 overflow-x-auto pb-1">
            {decisions.map((dec, idx) => {
              const changed = (draftChoices[dec.id] ?? dec.current_option_id) !== dec.current_option_id;
              const isCurrentTab = idx === safeIndex;
              return (
                <button
                  key={dec.id}
                  type="button"
                  onClick={() => setMobileIndex(idx)}
                  className={`tap shrink-0 cursor-pointer rounded-token border px-2.5 py-1.5 font-code text-xs whitespace-nowrap ${
                    isCurrentTab
                      ? "border-accent bg-accent text-on-accent font-bold"
                      : changed
                        ? "border-accent bg-accent-soft text-accent"
                        : dec.is_locked
                          ? "border-warn bg-warn-soft text-warn"
                          : "border-line bg-surface-2 text-fg"
                  }`}
                >
                  {idx + 1}. {dec.title.split(" ")[0]}
                </button>
              );
            })}
          </div>

          <DecisionCard
            decision={activeDecision}
            flows={flows}
            regions={regions}
            selectedId={draftChoices[activeDecision.id] ?? activeDecision.current_option_id}
            currency={currency}
            currentRoundNumber={currentRoundNumber}
            dataLevel={dataLevel}
            onSelect={onSelect}
          />

          <div className="mt-4 flex items-center justify-between gap-2 border-t border-line pt-3">
            <button
              type="button"
              disabled={safeIndex === 0}
              onClick={() => setMobileIndex((i) => Math.max(0, i - 1))}
              className="tap cursor-pointer rounded-token border border-line bg-surface-2 px-3 py-2 font-code text-xs text-fg disabled:cursor-not-allowed disabled:opacity-40"
            >
              ← {strings.decisionPrev}
            </button>
            <span className="font-code text-xs text-muted">
              {safeIndex + 1} / {decisions.length}
            </span>
            <button
              type="button"
              disabled={safeIndex >= decisions.length - 1}
              onClick={() => setMobileIndex((i) => Math.min(decisions.length - 1, i + 1))}
              className="tap cursor-pointer rounded-token border border-line bg-surface-2 px-3 py-2 font-code text-xs text-fg disabled:cursor-not-allowed disabled:opacity-40"
            >
              {strings.decisionNext} →
            </button>
          </div>
        </div>
      )}
    </section>
  );
}

// Barra fixa de orçamento e esforço em tempo real (sem tempo, disponibilidade nem nota).
import { useState } from "react";
import { formatCurrency, formatCurrencyDelta } from "../lib/format";
import { strings } from "../strings";
import type { QuoteResponse } from "../types";

interface QuoteBarProps {
  quote: QuoteResponse | null;
  currency: string;
  hasChanges: boolean;
  submitting: boolean;
  rehearsing: boolean;
  rehearsalUsed: boolean;
  onReset: () => void;
  onRehearse: () => void;
  onSubmit: () => void;
}

/** Resumo financeiro e de esforço sempre visível no desktop e fixo no rodapé do celular. */
export function QuoteBar({
  quote,
  currency,
  hasChanges,
  submitting,
  rehearsing,
  rehearsalUsed,
  onReset,
  onRehearse,
  onSubmit,
}: QuoteBarProps) {
  const [expanded, setExpanded] = useState(false);

  const effortPct =
    quote && quote.effort_limit > 0
      ? Math.min(100, Math.round((quote.effort_used / quote.effort_limit) * 100))
      : 0;
  const overBudget = quote ? quote.monthly_cost > quote.effective_budget : false;
  const overEffort = quote ? quote.effort_used > quote.effort_limit : false;
  const canSubmit = Boolean(quote?.is_valid) && !submitting;
  const floorApplied = quote ? quote.committed_floor > quote.calculated_cost : false;

  return (
    <aside
      aria-label={strings.monthlyCost}
      className="sticky bottom-0 z-30 border-t border-line bg-surface p-3 shadow-token lg:static lg:rounded-token lg:border lg:p-4"
    >
      {/* Cabeçalho compacto em duas linhas limpas no celular; coluna única no desktop */}
      <div className="space-y-2.5 lg:space-y-0">
        <div className="grid grid-cols-2 items-end gap-3 lg:grid-cols-1 lg:gap-3">
          <div className="min-w-0">
            <p className="text-xs text-muted">{strings.monthlyCost}</p>
            <p className={`truncate font-code text-base font-bold sm:text-lg ${overBudget ? "text-danger" : "text-fg"}`}>
              {quote ? formatCurrency(quote.monthly_cost, currency) : "—"}
              <span className="ml-0.5 text-[11px] font-normal text-muted">{strings.perMonth}</span>
            </p>
            {quote && (
              <p className="truncate text-[11px] text-muted">
                {strings.effectiveBudget}: {formatCurrency(quote.effective_budget, currency)}
              </p>
            )}
          </div>

          <div className="min-w-0 pb-0.5">
            <div className="flex items-center justify-between gap-2 text-xs text-muted">
              <span>{strings.effort}</span>
              <span className={`font-code font-bold ${overEffort ? "text-danger" : "text-fg"}`}>
                {quote ? `${quote.effort_used} / ${quote.effort_limit}` : "—"}
              </span>
            </div>
            <div className="mt-1.5 h-2 w-full overflow-hidden rounded-full bg-surface-2">
              <div
                className={`h-full transition-all ${overEffort ? "bg-[var(--color-danger)]" : "bg-[var(--color-accent)]"}`}
                style={{ width: `${effortPct}%` }}
              />
            </div>
          </div>
        </div>

        <div className="flex items-center gap-2 lg:mt-4 lg:flex-col lg:items-stretch">
          <button
            type="button"
            onClick={() => setExpanded((v) => !v)}
            className="tap shrink-0 cursor-pointer rounded-token border border-line bg-surface-2 px-3 py-2 font-code text-xs text-fg lg:hidden"
          >
            {expanded ? strings.close : strings.mobileSummaryTap}
          </button>
          <button
            type="button"
            disabled={!canSubmit || rehearsalUsed || rehearsing}
            onClick={onRehearse}
            className="tap hidden cursor-pointer rounded-token border border-accent bg-accent-soft px-3 py-2 font-code text-xs font-bold text-accent hover:bg-accent hover:text-on-accent disabled:cursor-not-allowed disabled:opacity-50 lg:block"
          >
            {rehearsing
              ? strings.rehearsing
              : rehearsalUsed
                ? strings.rehearsalUsed
                : strings.rehearseButton}
          </button>
          <button
            type="button"
            disabled={!canSubmit}
            onClick={onSubmit}
            className="tap flex-1 cursor-pointer rounded-token bg-accent px-4 py-2.5 font-code text-sm font-bold text-on-accent disabled:cursor-not-allowed disabled:opacity-50 lg:flex-none"
          >
            {submitting ? strings.deploying : strings.deployButton}
          </button>
          {hasChanges && (
            <button
              type="button"
              onClick={onReset}
              className="tap hidden cursor-pointer rounded-token border border-line bg-surface-2 px-3 py-2 font-code text-xs text-muted hover:border-accent hover:text-fg lg:block"
            >
              {strings.resetChanges}
            </button>
          )}
        </div>
      </div>

      {/* Detalhes sempre abertos no desktop; expansíveis no celular */}
      <div
        className={`${expanded ? "mt-3 block max-h-[50vh] overflow-y-auto border-t border-line pt-3" : "hidden"} lg:mt-4 lg:block lg:max-h-none lg:border-t lg:border-line lg:pt-3`}
      >
        {quote && (
          <dl className="space-y-1.5 text-xs">
            <div className="flex justify-between gap-2">
              <dt className="text-muted">{strings.baseBudget}</dt>
              <dd className="font-code text-fg">{formatCurrency(quote.budget_monthly, currency)}</dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-muted">{strings.cashAppliedLabel}</dt>
              <dd
                className={`font-code ${quote.applied_cash < 0 ? "text-danger" : quote.applied_cash > 0 ? "text-ok" : "text-fg"}`}
              >
                {formatCurrencyDelta(quote.applied_cash, currency)}
              </dd>
            </div>
            <div className="flex justify-between gap-2 text-[11px] text-muted">
              <dt>Conta do teto</dt>
              <dd className="font-code text-fg">
                {formatCurrency(quote.budget_monthly, currency)} {quote.applied_cash >= 0 ? "+" : "−"}{" "}
                {formatCurrency(Math.abs(quote.applied_cash), currency)} ={" "}
                {formatCurrency(quote.effective_budget, currency)}
              </dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-muted">{strings.cashBalance}</dt>
              <dd className="font-code text-muted">{formatCurrencyDelta(quote.cash_balance, currency)}</dd>
            </div>
            {quote.discount_amount > 0 && (
              <div className="flex justify-between gap-2">
                <dt className="text-muted">{strings.discountLabel}</dt>
                <dd className="font-code text-ok">-{formatCurrency(quote.discount_amount, currency)}</dd>
              </div>
            )}
            {quote.committed_floor > 0 && (
              <div className="flex justify-between gap-2">
                <dt className="text-muted">{strings.contractFloorLabel}</dt>
                <dd className={`font-code ${floorApplied ? "font-bold text-warn" : "text-muted"}`}>
                  {formatCurrency(quote.committed_floor, currency)}
                </dd>
              </div>
            )}
            {quote.discountable_cap !== null && quote.discountable_cap > 0 && (
              <div className="flex justify-between gap-2 text-[11px] text-muted">
                <dt>Base com desconto</dt>
                <dd className="font-code text-fg">
                  até {formatCurrency(quote.discountable_cap, currency)}
                </dd>
              </div>
            )}
          </dl>
        )}

        {quote && quote.proposed_contract_floor > 0 && quote.proposed_contract_end_round !== null && (
          <p className="mt-3 rounded-token border border-warn bg-warn-soft p-2.5 font-code text-[11px] text-warn">
            Você pagará no mínimo {formatCurrency(quote.proposed_contract_floor, currency)} por mês
            até o fim da rodada {quote.proposed_contract_end_round}.
          </p>
        )}

        {quote && quote.exceeds_cost_zero_at && quote.cost_zero_at_effective !== null ? (
          <p className="mt-3 rounded-token border border-danger bg-danger-soft p-2.5 font-code text-[11px] text-danger">
            O custo faturado passa da faixa &quot;zera em&quot; ({formatCurrency(quote.cost_zero_at_effective, currency)}) — pontuação de custo seria zero.
          </p>
        ) : quote && quote.exceeds_cost_target && quote.cost_target_effective !== null ? (
          <p className="mt-3 rounded-token border border-warn bg-warn-soft p-2.5 font-code text-[11px] text-warn">
            O custo faturado passa da meta ({formatCurrency(quote.cost_target_effective, currency)}).
          </p>
        ) : null}

        <button
          type="button"
          disabled={!canSubmit || rehearsalUsed || rehearsing}
          onClick={onRehearse}
          className="tap mt-3 w-full cursor-pointer rounded-token border border-accent bg-accent-soft px-3 py-2 font-code text-xs font-bold text-accent disabled:cursor-not-allowed disabled:opacity-50 lg:hidden"
        >
          {rehearsing
            ? strings.rehearsing
            : rehearsalUsed
              ? strings.rehearsalUsed
              : strings.rehearseButton}
        </button>

        {quote && quote.effort_breakdown.length > 0 && (
          <div className="mt-3 border-t border-line pt-2.5">
            <p className="font-code text-xs font-bold text-fg">Trocas no rascunho</p>
            <ul className="mt-1.5 space-y-1 text-xs text-muted">
              {quote.effort_breakdown.map((item) => (
                <li key={item.decision_id} className="flex justify-between gap-2">
                  <span className="truncate">
                    {item.decision_title}: {item.to_option_label}
                  </span>
                  <span className="shrink-0 font-code text-fg">
                    {item.data_extra > 0
                      ? `${item.base_effort}+${item.data_extra}=${item.total_effort}`
                      : item.total_effort}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        )}

        {quote && quote.violations.length > 0 ? (
          <div className="mt-3 rounded-token border border-danger bg-danger-soft p-2.5 text-xs text-fg">
            <p className="font-code font-bold text-danger">{strings.violationsTitle}</p>
            <ul className="mt-1 list-disc space-y-1 pl-4">
              {quote.violations.map((v) => (
                <li key={v}>{v}</li>
              ))}
            </ul>
          </div>
        ) : (
          <p className="mt-3 text-xs text-ok">{strings.validProposal}</p>
        )}

        {quote && (
          <div className="mt-3 border-t border-line pt-2.5 text-xs text-muted">
            <p className="font-code font-bold text-fg">{strings.missingTitle}</p>
            <ul className="mt-1 list-disc space-y-1 pl-4">
              {quote.missing_to_estimate.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          </div>
        )}

        {hasChanges && (
          <button
            type="button"
            onClick={onReset}
            className="tap mt-3 w-full cursor-pointer rounded-token border border-line bg-surface-2 px-3 py-2 font-code text-xs text-muted hover:border-accent hover:text-fg lg:hidden"
          >
            {strings.resetChanges}
          </button>
        )}
      </div>
    </aside>
  );
}

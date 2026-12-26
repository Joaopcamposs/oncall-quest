// Fechamento final da partida com nota, linha do tempo e caminhos alternativos.
import { Link } from "react-router-dom";
import { formatCurrency, formatCurrencyDelta, formatScore } from "../lib/format";
import { strings } from "../strings";
import type { DecisionInfo, FinalSummary, HistoryEntry } from "../types";

interface FinalSummaryPanelProps {
  summary: FinalSummary;
  history: HistoryEntry[];
  decisions: DecisionInfo[];
  currency: string;
}

function optionLabel(decisions: DecisionInfo[], decisionId: string, optionId: string): string {
  const dec = decisions.find((d) => d.id === decisionId);
  return dec?.options.find((o) => o.id === optionId)?.label ?? optionId;
}

/** Tela final exibida somente após a conclusão de todas as rodadas. */
export function FinalSummaryPanel({
  summary,
  history,
  decisions,
  currency,
}: FinalSummaryPanelProps) {
  return (
    <div className="space-y-4">
      <section className="rounded-token border border-line bg-surface p-5">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <p className="font-code text-xs text-muted">{strings.finalTitle}</p>
            <h2 className="mt-1 text-2xl font-bold text-fg">
              {strings.finalScoreLabel}: {formatScore(summary.final_score)} / 100
            </h2>
            <p className="mt-1 text-sm text-muted">
              {strings.finalCashLabel}:{" "}
              <strong className={summary.final_cash_balance < 0 ? "text-danger" : "text-ok"}>
                {formatCurrencyDelta(summary.final_cash_balance, currency)}
              </strong>
            </p>
          </div>
          <div className="rounded-token border border-accent bg-accent-soft px-5 py-3 text-center font-code text-accent">
            <div className="text-xs">{strings.gradeLabel}</div>
            <div className="text-4xl font-bold leading-none">{summary.grade}</div>
          </div>
        </div>

        <div className="mt-4 border-t border-line pt-3">
          <h3 className="font-code text-xs font-bold text-accent">{strings.trapNoteTitle}</h3>
          <p className="mt-1 text-sm text-fg">{summary.trap_note}</p>
        </div>
      </section>

      {/* Linha do tempo das rodadas */}
      <section className="rounded-token border border-line bg-surface p-4">
        <h3 className="text-sm font-bold text-fg">{strings.timelineTitle}</h3>
        <div className="mt-3 space-y-3">
          {history.map((entry) => (
            <div key={entry.round_number} className="border-b border-line pb-3 last:border-b-0 last:pb-0">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <span className="font-code text-xs text-muted">
                    {strings.roundLabel} {entry.round_number}
                  </span>
                  <h4 className="text-sm font-bold text-fg">{entry.result.round_title}</h4>
                </div>
                <div className="flex items-center gap-2 font-code text-xs">
                  <span className="text-muted">{formatCurrency(entry.result.monthly_cost, currency)}</span>
                  <span className="rounded-full border border-line bg-surface-2 px-2 py-0.5 font-bold text-fg">
                    {entry.result.grade} · {formatScore(entry.result.score)}
                  </span>
                </div>
              </div>
              <div className="mt-2 flex flex-wrap gap-1.5 text-[11px] text-muted">
                {decisions.map((dec) => (
                  <span key={dec.id} className="rounded border border-line bg-bg px-2 py-0.5">
                    {dec.title.split(" ")[0]}:{" "}
                    <strong className="text-fg">
                      {optionLabel(decisions, dec.id, entry.choices[dec.id] ?? dec.current_option_id)}
                    </strong>
                  </span>
                ))}
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* Outros caminhos que funcionam (do gabarito) */}
      <section className="rounded-token border border-line bg-surface p-4">
        <h3 className="text-sm font-bold text-fg">{strings.altPathsTitle}</h3>
        <div className="mt-3 grid grid-cols-1 gap-3 md:grid-cols-2">
          {summary.example_paths.map((path) => (
            <article key={path.id} className="flex flex-col border-l-2 border-accent pl-3">
              <div className="flex items-center justify-between gap-2">
                <h4 className="font-code text-sm font-bold text-fg">{path.title}</h4>
                <span className="rounded-full border border-ok bg-ok-soft px-2 py-0.5 font-code text-xs font-bold text-ok">
                  {path.grade} · {formatScore(path.final_score)}
                </span>
              </div>
              <p className="mt-1 text-xs text-muted">{path.summary}</p>
              <p className="mt-2 font-code text-[11px] text-muted">
                {strings.pathRoundScores}: {path.round_scores.map((s) => formatScore(s)).join(" → ")}
              </p>
            </article>
          ))}
        </div>
      </section>

      <div className="flex flex-wrap justify-between gap-2">
        <Link
          to="/guide"
          className="tap inline-flex items-center rounded-token border border-line bg-surface-2 px-4 py-2.5 font-code text-xs text-fg hover:border-accent"
        >
          {strings.howItCalculates}
        </Link>
        <Link
          to="/"
          className="tap inline-flex items-center rounded-token bg-accent px-5 py-2.5 font-code text-sm font-bold text-on-accent"
        >
          {strings.playAnother}
        </Link>
      </div>
    </div>
  );
}

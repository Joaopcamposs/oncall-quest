// Resultado de uma rodada: nota, critérios, explicação e gancho da próxima.
import type { CriterionResult, Grade, RoundResult } from "../types";
import { Markdown } from "./Markdown";
import { Button } from "./Feedback";

/** Cor do token por nota. */
export const GRADE_COLOR: Record<Grade, string> = { S: "text-accent", A: "text-ok", B: "text-warn", C: "text-danger" };

/** Selo com a letra da nota. */
export function GradeBadge({ grade, size = "lg" }: { grade: Grade; size?: "lg" | "md" }) {
  return (
    <span
      aria-label={`Nota ${grade}`}
      className={`inline-grid place-items-center rounded-token border-2 border-current font-black ${GRADE_COLOR[grade]} ${size === "lg" ? "h-24 w-24 text-6xl" : "h-12 w-12 text-2xl"}`}
    >
      {grade}
    </span>
  );
}

/** Uma linha de critério: acerto, perda ou penalidade, com texto além da cor. */
function CriterionRow({ c }: { c: CriterionResult }) {
  const penalty = c.kind === "penalty";
  const icon = penalty ? (c.hit ? "❌" : "⬜") : c.hit ? "✅" : "⬜";
  const status = penalty ? (c.hit ? "penalidade aplicada" : "sem penalidade") : c.hit ? "acertou" : "perdeu";
  const tone = penalty && c.hit ? "border-danger bg-danger-soft" : c.hit ? "border-ok bg-ok-soft" : "border-line bg-surface";
  return (
    <li className={`rounded-token border p-3 ${tone}`}>
      <div className="flex items-start gap-2">
        <span aria-hidden>{icon}</span>
        <div className="flex-1">
          <p className="font-semibold">{c.label} <span className="sr-only">({status})</span></p>
          <p className="text-sm text-muted mt-0.5">{c.feedback}</p>
        </div>
        <span className="text-sm font-code whitespace-nowrap">{c.earned > 0 ? "+" : ""}{c.earned}/{penalty ? c.points : `${c.points}`}</span>
      </div>
    </li>
  );
}

/** Tela de resultado; `onNext` avança para a próxima rodada ou o resumo. */
export function ResultView({ result, onNext, nextLabel }: { result: RoundResult; onNext: () => void; nextLabel?: string }) {
  return (
    <div className="mx-auto max-w-3xl space-y-8 p-4 md:p-8">
      <header className="flex flex-col items-center gap-3 text-center">
        <GradeBadge grade={result.grade} />
        <p className="text-2xl font-bold">{result.score} / {result.max} pontos</p>
      </header>

      <section aria-label="Critérios">
        <h2 className="mb-3 text-lg font-bold">Critérios</h2>
        <ul className="space-y-2">{result.criteria.map((c) => <CriterionRow key={c.id} c={c} />)}</ul>
      </section>

      <section aria-label="Explicação" className="rounded-token border border-line bg-surface p-4 md:p-6">
        <Markdown>{result.explanation}</Markdown>
      </section>

      {result.next_narrative && (
        <section aria-label="Próximo capítulo" className="rounded-token border border-accent bg-accent-soft p-4 md:p-6">
          <Markdown>{result.next_narrative}</Markdown>
        </section>
      )}

      <div className="flex justify-center">
        <Button onClick={onNext}>{nextLabel ?? (result.next_round_id ? "Próxima rodada" : "Ver resumo final")}</Button>
      </div>
    </div>
  );
}

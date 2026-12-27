// Resultado de uma rodada: nota, critérios, explicação e gancho da próxima.
import { useEffect } from "react";
import type { CriterionResult, Ending, Grade, RoundResult } from "../types";
import { InlineMarkdown, Markdown } from "./Markdown";
import { Button } from "./Feedback";

/** Cor do token por nota. */
export const GRADE_COLOR: Record<Grade, string> = { S: "text-accent", A: "text-ok", B: "text-warn", C: "text-danger" };

const ENDING_BADGE: Record<Ending, { label: string; style: string }> = {
  good: { label: "Desfecho bom", style: "border-ok bg-ok-soft text-ok" },
  medium: { label: "Desfecho médio", style: "border-warn bg-warn-soft text-warn" },
  bad: { label: "Desfecho ruim", style: "border-danger bg-danger-soft text-danger" },
};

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

/** Uma linha de critério: acerto, perda ou penalidade sofrida, com texto além da cor. */
function CriterionRow({ c }: { c: CriterionResult }) {
  const penalty = c.kind === "penalty";
  const isPartial = !penalty && c.partial;
  const icon = penalty ? "❌" : c.hit ? "✅" : isPartial ? "🟨" : "⬜";
  const interpreted = (c.hit || isPartial) && c.source === "llm";
  const status = penalty
    ? "penalidade aplicada"
    : isPartial
      ? "parcial (interpretado)"
      : interpreted
        ? "acertou (interpretado)"
        : c.hit
          ? "acertou"
          : "perdeu";
  const tone = penalty
    ? "border-danger bg-danger-soft"
    : c.hit
      ? "border-ok bg-ok-soft"
      : isPartial
        ? "border-warn bg-warn-soft"
        : "border-line bg-surface";
  const points = penalty
    ? `${c.earned}`
    : isPartial
      ? `${c.earned}/${c.points}`
      : `${c.earned > 0 ? "+" : ""}${c.earned}/${c.points}`;
  const feedbackText = c.feedback.trim()
    || (c.kind === "evidence" && !c.hit && !c.partial
      ? "Você não abriu as telas que sustentam essa conclusão."
      : "");
  return (
    <li className={`rounded-token border p-3 ${tone}`}>
      <div className="flex items-start gap-2">
        <span aria-hidden>{icon}</span>
        <div className="min-w-0 flex-1">
          <p className="font-semibold"><InlineMarkdown>{c.label}</InlineMarkdown> <span className="sr-only">({status})</span></p>
          {feedbackText && (
            <p className="mt-0.5 text-sm text-muted"><InlineMarkdown>{feedbackText}</InlineMarkdown></p>
          )}
          {interpreted && (
            <p className="mt-1 text-xs text-muted">
              <span className={penalty ? "font-semibold text-danger" : isPartial ? "font-semibold text-warn" : "font-semibold text-ok"}>
                {penalty ? "penalidade (interpretado)" : isPartial ? "parcial (interpretado)" : "acertou (interpretado)"}
              </span>
              {c.quote ? <> — “{c.quote}”</> : null}
            </p>
          )}
        </div>
        <span className="font-code text-sm whitespace-nowrap">{points}</span>
      </div>
    </li>
  );
}

/** Miolo do resultado (nota, critérios, penalidades e explicação), sem rolagem automática nem botão de avançar. */
export function ResultDetails({ result, showNextNarrative = true }: { result: RoundResult; showNextNarrative?: boolean }) {
  const scored = result.criteria.filter((c) => c.kind !== "penalty");
  const suffered = result.criteria.filter((c) => c.kind === "penalty" && c.hit);
  const avoided = result.criteria.filter((c) => c.kind === "penalty" && !c.hit);
  return (
    <div className="space-y-6">
      <header className="flex flex-col items-center gap-3 text-center">
        <GradeBadge grade={result.grade} />
        <p className="text-2xl font-bold">{result.score} / {result.max} pontos</p>
        {result.ending && (
          <span
            className={`inline-flex items-center rounded-full border px-3 py-1 font-code text-xs font-bold ${ENDING_BADGE[result.ending].style}`}
          >
            {ENDING_BADGE[result.ending].label}
          </span>
        )}
        {result.judge === "failed" && (
          <p role="status" className="rounded-token border border-warn bg-warn-soft px-3 py-1 text-xs text-warn">
            Nota sem interpretação do LLM.
          </p>
        )}
      </header>

      <section aria-label="Critérios">
        <h2 className="mb-3 text-lg font-bold">Critérios</h2>
        <ul className="space-y-2">{scored.map((c) => <CriterionRow key={c.id} c={c} />)}</ul>
      </section>

      {suffered.length > 0 && (
        <section aria-label="Penalidades">
          <h2 className="mb-3 text-lg font-bold">Penalidades</h2>
          <ul className="space-y-2">{suffered.map((c) => <CriterionRow key={c.id} c={c} />)}</ul>
        </section>
      )}
      {avoided.length > 0 && (
        <p className="text-sm text-ok">✓ Sem penalidade: {avoided.map((c) => c.label.replaceAll("`", "")).join("; ")}.</p>
      )}

      <section aria-label="Explicação" className="rounded-token border border-line bg-surface p-4 md:p-6">
        <Markdown>{result.explanation}</Markdown>
      </section>

      {showNextNarrative && result.next_narrative && (
        <section aria-label="Próximo capítulo" className="rounded-token border border-accent bg-accent-soft p-4 md:p-6">
          <Markdown>{result.next_narrative}</Markdown>
        </section>
      )}
    </div>
  );
}

/** Tela de resultado; `onNext` avança para a próxima rodada ou o resumo. */
export function ResultView({ result, onNext, nextLabel }: { result: RoundResult; onNext: () => void; nextLabel?: string }) {
  // O resultado entra no lugar do formulário, com a página já rolada: volta ao topo para mostrar a nota.
  // Com chaves de propósito: o Chrome recente devolve uma Promise em scrollTo, e o React a tomaria por função de limpeza.
  useEffect(() => {
    window.scrollTo(0, 0);
  }, []);
  return (
    <div className="mx-auto max-w-3xl space-y-8 p-4 md:p-8">
      <ResultDetails result={result} />

      <div className="flex justify-center">
        <Button onClick={onNext}>{nextLabel ?? (result.next_round_id ? "Próxima rodada" : "Ver resumo final")}</Button>
      </div>
    </div>
  );
}

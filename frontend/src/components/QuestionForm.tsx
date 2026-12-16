// Formulário das perguntas da rodada, com contador de caracteres.
import { useState } from "react";
import type { Question } from "../types";
import { Button } from "./Feedback";
import { InlineMarkdown } from "./Markdown";

interface Props {
  questions: Question[];
  submitting: boolean;
  /** Rascunho a restaurar (ao recarregar a página). */
  initial: Record<string, string>;
  /** Chamado a cada edição para guardar o rascunho. */
  onDraft: (answers: Record<string, string>) => void;
  onSubmit: (answers: Record<string, string>) => void;
}

/** Só envia quando todas as perguntas têm resposta; o botão fica colado ao fim da tela no celular. */
export function QuestionForm({ questions, submitting, initial, onDraft, onSubmit }: Props) {
  const [answers, setAnswers] = useState<Record<string, string>>(() =>
    Object.fromEntries(questions.map((q) => [q.id, (initial[q.id] ?? "").slice(0, q.max_chars)]).filter((e) => e[1])),
  );
  const allFilled = questions.every((q) => (answers[q.id] ?? "").trim().length > 0);

  return (
    <form
      aria-label="Perguntas da rodada"
      className="space-y-5"
      onSubmit={(e) => {
        e.preventDefault();
        if (allFilled && !submitting) onSubmit(answers);
      }}
    >
      {questions.map((q, i) => {
        const value = answers[q.id] ?? "";
        const left = q.max_chars - value.length;
        return (
          <div key={q.id}>
            <label htmlFor={`ans-${q.id}`} className="block font-semibold mb-1.5">
              {i + 1}. <InlineMarkdown>{q.prompt}</InlineMarkdown>
            </label>
            <textarea
              id={`ans-${q.id}`}
              value={value}
              maxLength={q.max_chars}
              rows={4}
              disabled={submitting}
              onChange={(e) => {
                const next = { ...answers, [q.id]: e.target.value };
                setAnswers(next);
                onDraft(next);
              }}
              aria-describedby={`cnt-${q.id}`}
              className="w-full resize-y rounded-token border border-line bg-surface-2 p-2.5 text-base placeholder:text-muted disabled:opacity-60"
              placeholder="Escreva sua resposta…"
            />
            <p id={`cnt-${q.id}`} className={`text-right text-xs ${left < 50 ? "text-warn" : "text-muted"}`}>
              {value.length}/{q.max_chars}
            </p>
          </div>
        );
      })}
      <div className="space-y-1 max-lg:sticky max-lg:bottom-0 max-lg:-mx-4 max-lg:border-t max-lg:border-line max-lg:bg-app max-lg:px-4 max-lg:py-2">
        <Button type="submit" disabled={!allFilled || submitting}>
          {submitting ? "Enviando…" : "Enviar respostas"}
        </Button>
        {!allFilled && <p className="text-xs text-muted">Responda todas as perguntas para enviar.</p>}
      </div>
    </form>
  );
}

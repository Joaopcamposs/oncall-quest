// Formulário das perguntas da rodada, com contador de caracteres.
import { useState } from "react";
import type { Question } from "../types";
import { Button } from "./Feedback";

interface Props {
  questions: Question[];
  submitting: boolean;
  onSubmit: (answers: Record<string, string>) => void;
}

/** Só envia quando todas as perguntas têm resposta. */
export function QuestionForm({ questions, submitting, onSubmit }: Props) {
  const [answers, setAnswers] = useState<Record<string, string>>({});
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
              {i + 1}. {q.prompt}
            </label>
            <textarea
              id={`ans-${q.id}`}
              value={value}
              maxLength={q.max_chars}
              rows={4}
              disabled={submitting}
              onChange={(e) => setAnswers((a) => ({ ...a, [q.id]: e.target.value }))}
              aria-describedby={`cnt-${q.id}`}
              className="w-full resize-y rounded-token border border-line bg-surface-2 p-2.5 text-sm placeholder:text-muted disabled:opacity-60"
              placeholder="Escreva sua resposta…"
            />
            <p id={`cnt-${q.id}`} className={`text-right text-xs ${left < 50 ? "text-warn" : "text-muted"}`}>
              {value.length}/{q.max_chars}
            </p>
          </div>
        );
      })}
      <Button type="submit" disabled={!allFilled || submitting}>
        {submitting ? "Enviando…" : "Enviar respostas"}
      </Button>
      {!allFilled && <p className="text-xs text-muted">Responda todas as perguntas para enviar.</p>}
    </form>
  );
}

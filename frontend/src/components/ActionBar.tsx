// Barra de ações do turno: botões de investigação/escolha e caixa de texto quando uma ação `reply` é aberta.
import { useEffect, useState } from "react";
import type { PublicAction } from "../types";
import { Button } from "./Feedback";
import { InlineMarkdown } from "./Markdown";

interface Props {
  actions: PublicAction[];
  disabled: boolean;
  onAction: (actionId: string, text?: string) => void;
}

/** Ações disponíveis no nó atual; `reply` expande um formulário com contador de caracteres. */
export function ActionBar({ actions, disabled, onAction }: Props) {
  const [openReplyId, setOpenReplyId] = useState<string | null>(null);
  const [text, setText] = useState("");
  const activeReply = actions.find((a) => a.id === openReplyId && a.kind === "reply") ?? null;

  useEffect(() => {
    const viewport = window.visualViewport;
    const reveal = () => {
      const field = document.activeElement;
      if (!(field instanceof HTMLTextAreaElement)) return;
      field.scrollIntoView({ block: window.innerHeight < 320 ? "start" : "nearest" });
    };
    viewport?.addEventListener("resize", reveal);
    return () => viewport?.removeEventListener("resize", reveal);
  }, []);

  if (actions.length === 0) return null;

  if (activeReply) {
    const maxChars = activeReply.max_chars ?? 800;
    const left = maxChars - text.length;
    const canSend = text.trim().length > 0 && !disabled;

    return (
      <form
        aria-label="Responder no turno"
        className="space-y-3 rounded-token border border-accent bg-surface p-3.5"
        onSubmit={(e) => {
          e.preventDefault();
          if (canSend) onAction(activeReply.id, text);
        }}
      >
        <div>
          <label htmlFor={`reply-${activeReply.id}`} className="mb-1.5 block text-sm font-semibold">
            <InlineMarkdown>{activeReply.prompt ?? activeReply.label}</InlineMarkdown>
          </label>
          <textarea
            id={`reply-${activeReply.id}`}
            value={text}
            maxLength={maxChars}
            rows={3}
            disabled={disabled}
            autoFocus
            onChange={(e) => setText(e.target.value)}
            aria-describedby={`reply-cnt-${activeReply.id}`}
            className="w-full resize-y scroll-mt-14 scroll-mb-24 rounded-token border border-line bg-surface-2 p-2.5 text-base placeholder:text-muted disabled:opacity-60"
            placeholder="Escreva sua resposta…"
          />
          <p id={`reply-cnt-${activeReply.id}`} className={`text-right text-xs ${left < 50 ? "text-warn" : "text-muted"}`}>
            {text.length}/{maxChars}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button type="submit" disabled={!canSend}>
            {disabled ? "Enviando…" : "Enviar"}
          </Button>
          <Button
            type="button"
            variant="ghost"
            disabled={disabled}
            onClick={() => {
              setOpenReplyId(null);
              setText("");
            }}
          >
            Cancelar
          </Button>
        </div>
      </form>
    );
  }

  return (
    <section aria-label="O que você faz?" className="space-y-2.5 rounded-token border border-line bg-surface p-3.5">
      <h2 className="font-code text-xs font-bold uppercase tracking-wider text-muted">O que você faz?</h2>
      <div className="flex flex-wrap gap-2">
        {actions.map((action) => {
          if (action.kind === "reply") {
            return (
              <Button
                key={action.id}
                type="button"
                disabled={disabled}
                onClick={() => {
                  setOpenReplyId(action.id);
                  setText("");
                }}
              >
                {action.label}
              </Button>
            );
          }
          return (
            <Button
              key={action.id}
              type="button"
              variant="ghost"
              disabled={disabled}
              className="text-left"
              onClick={() => onAction(action.id)}
            >
              {action.kind === "investigate" && <span aria-hidden>🔎 </span>}
              {action.label}
            </Button>
          );
        })}
      </div>
    </section>
  );
}

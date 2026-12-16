// Drawer lateral com o glossário do cenário e busca sem acento.
import { useEffect, useRef, useState } from "react";
import type { GlossaryEntry } from "../types";
import { Empty } from "./Feedback";
import { InlineMarkdown } from "./Markdown";

interface Props {
  open: boolean;
  onClose: () => void;
  entries: GlossaryEntry[];
}

/** Diálogo modal: foca a busca ao abrir e fecha com Esc. */
export function GlossaryDrawer({ open, onClose, entries }: Props) {
  const [q, setQ] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!open) return;
    inputRef.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;
  const norm = (s: string) => s.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase();
  const filtered = entries.filter((e) => norm(e.term + " " + e.definition).includes(norm(q)));

  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      <div className="absolute inset-0 bg-black/50" onClick={onClose} aria-hidden />
      <aside role="dialog" aria-modal="true" aria-label="Glossário" className="relative flex max-h-dvh w-full max-w-md flex-col bg-surface border-l border-line shadow-token">
        <header className="flex items-center justify-between border-b border-line p-4">
          <h2 className="text-lg font-bold">📚 Glossário</h2>
          <button onClick={onClose} aria-label="Fechar glossário" className="tap rounded-token px-2 py-1 hover:bg-surface-2">✕</button>
        </header>
        <div className="p-4 pb-2">
          <label htmlFor="glossary-search" className="sr-only">Buscar no glossário</label>
          <input
            id="glossary-search"
            ref={inputRef}
            type="search"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Buscar termo…"
            className="tap w-full rounded-token border border-line bg-surface-2 px-3 py-2 text-base"
          />
        </div>
        <div className="flex-1 overflow-y-auto px-4 pb-4">
          {filtered.length === 0 ? (
            <Empty>{entries.length === 0 ? "Este cenário não tem glossário." : "Nenhum termo encontrado."}</Empty>
          ) : (
            <dl className="space-y-4">
              {filtered.map((e) => (
                <div key={e.term}>
                  <dt className="font-semibold text-accent"><InlineMarkdown>{e.term}</InlineMarkdown></dt>
                  <dd className="text-sm text-muted"><InlineMarkdown>{e.definition}</InlineMarkdown></dd>
                </div>
              ))}
            </dl>
          )}
        </div>
      </aside>
    </div>
  );
}

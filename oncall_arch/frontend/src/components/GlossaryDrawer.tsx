// Painel lateral de glossário com explicações de uma frase e exemplos concretos.
import { useMemo, useState } from "react";
import { strings } from "../strings";
import type { GlossaryEntry } from "../types";

interface GlossaryDrawerProps {
  open: boolean;
  entries: GlossaryEntry[];
  onClose: () => void;
}

/** Gaveta pesquisável exibida sobre a mesa de controle sem perder o rascunho. */
export function GlossaryDrawer({ open, entries, onClose }: GlossaryDrawerProps) {
  const [query, setQuery] = useState("");

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return entries;
    return entries.filter(
      (item) =>
        item.term.toLowerCase().includes(q) ||
        item.definition.toLowerCase().includes(q) ||
        item.example.toLowerCase().includes(q),
    );
  }, [entries, query]);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/60" role="dialog" aria-modal="true" aria-label={strings.glossary}>
      <div className="flex h-full w-full max-w-md flex-col border-l border-line bg-surface p-4 shadow-token">
        <div className="flex items-center justify-between gap-2 border-b border-line pb-3">
          <h2 className="text-lg font-bold text-fg">{strings.glossary}</h2>
          <button
            type="button"
            onClick={onClose}
            className="tap cursor-pointer rounded-token border border-line bg-surface-2 px-3 py-1.5 font-code text-xs text-fg hover:border-accent"
          >
            {strings.close}
          </button>
        </div>

        <label className="mt-3 block">
          <span className="sr-only">{strings.glossarySearchPlaceholder}</span>
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={strings.glossarySearchPlaceholder}
            className="w-full rounded-token border border-line bg-bg px-3 py-2 text-sm text-fg placeholder:text-muted focus:border-accent"
          />
        </label>

        <div className="mt-3 flex-1 space-y-3 overflow-y-auto pr-1">
          {filtered.length === 0 ? (
            <p className="text-sm text-muted">{strings.glossaryEmpty}</p>
          ) : (
            filtered.map((entry) => (
              <div key={entry.term} className="border-b border-line pb-3">
                <h3 className="font-code text-sm font-bold text-accent">{entry.term}</h3>
                <p className="mt-1 text-sm text-fg">{entry.definition}</p>
                <p className="mt-1 text-xs text-muted">Ex.: {entry.example}</p>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}

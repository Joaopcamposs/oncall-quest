// Abas da rodada no celular (Caso, Investigar, Responder), no padrão WAI-ARIA com setas.
import type { KeyboardEvent, ReactNode } from "react";

/** Identificador de cada aba da rodada. */
export type TabId = "case" | "investigate" | "answer";

/** Abas na ordem em que aparecem. */
export const TABS: { id: TabId; label: string }[] = [
  { id: "case", label: "Caso" },
  { id: "investigate", label: "Investigar" },
  { id: "answer", label: "Responder" },
];

/** Barra de abas fixa no topo ao rolar; some a partir de lg, onde tudo aparece junto. */
export function RoundTabs({ active, onChange }: { active: TabId; onChange: (id: TabId) => void }) {
  function onKeyDown(e: KeyboardEvent<HTMLDivElement>) {
    const i = TABS.findIndex((t) => t.id === active);
    const target = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: TABS.length - 1 }[e.key];
    if (target === undefined) return;
    e.preventDefault();
    const next = TABS[(target + TABS.length) % TABS.length]!;
    onChange(next.id);
    document.getElementById(`tab-${next.id}`)?.focus();
  }

  return (
    <div role="tablist" aria-label="Seções da rodada" onKeyDown={onKeyDown} className="sticky top-0 z-20 -mx-4 flex border-b border-line bg-app px-4 lg:hidden">
      {TABS.map((t) => (
        <button
          key={t.id}
          role="tab"
          id={`tab-${t.id}`}
          aria-selected={active === t.id}
          aria-controls={`panel-${t.id}`}
          tabIndex={active === t.id ? 0 : -1}
          onClick={() => onChange(t.id)}
          className={`tap flex-1 border-b-2 px-2 font-code text-sm font-bold ${active === t.id ? "border-accent text-accent" : "border-transparent text-muted"}`}
        >
          {t.label}
        </button>
      ))}
    </div>
  );
}

/** Painel de uma aba: todos ficam montados; abaixo de lg só o ativo aparece (nada se perde ao trocar). */
export function RoundTabPanel({ id, active, className = "", children }: { id: TabId; active: boolean; className?: string; children: ReactNode }) {
  return (
    <div role="tabpanel" id={`panel-${id}`} aria-labelledby={`tab-${id}`} data-active={active} className={`${active ? "" : "max-lg:hidden"} ${className}`}>
      {children}
    </div>
  );
}

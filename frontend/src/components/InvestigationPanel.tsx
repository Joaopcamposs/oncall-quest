// Painel de investigação: lista de artefatos com filtro por tipo e visualização do selecionado.
import { useMemo, useRef, useState } from "react";
import type { Artifact, ArtifactType } from "../types";
import { ARTIFACT_ICON, ARTIFACT_LABEL } from "../lib/format";
import { ArtifactView } from "./ArtifactView";
import { Button, Empty } from "./Feedback";
import { InlineMarkdown } from "./Markdown";

interface Props {
  artifacts: Artifact[];
  opened: Set<string>;
  onOpen: (artifactId: string) => void;
}

/**
 * Abrir um artefato chama `onOpen` (que registra no backend). No celular a lista ocupa a aba em altura natural
 * e, ao tocar, o artefato toma o lugar dela, com "Voltar à lista"; no desktop lista e artefato ficam juntos.
 */
export function InvestigationPanel({ artifacts, opened, onOpen }: Props) {
  const [filter, setFilter] = useState<ArtifactType | "all">("all");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const root = useRef<HTMLElement>(null);

  const types = useMemo(() => [...new Set(artifacts.map((a) => a.type))], [artifacts]);
  const visible = filter === "all" ? artifacts : artifacts.filter((a) => a.type === filter);
  const selected = artifacts.find((a) => a.id === selectedId) ?? null;
  const openedCount = artifacts.filter((a) => opened.has(a.id)).length;

  function choose(id: string | null) {
    setSelectedId(id);
    if (id) onOpen(id);
    root.current?.scrollIntoView?.({ block: "start" });
  }

  return (
    <section ref={root} aria-label="Painel de investigação" className="flex min-h-0 min-w-0 flex-1 scroll-mt-14 flex-col rounded-token border border-line bg-surface">
      <header className="border-b border-line p-3">
        <h2 className="font-bold">🔎 Painel de investigação</h2>
        <p className="text-xs text-muted">{openedCount} de {artifacts.length} artefatos abertos</p>
        <div role="group" aria-label="Filtrar por tipo" className="-mx-3 mt-2 flex gap-1.5 overflow-x-auto px-3 pb-1 lg:flex-wrap lg:overflow-visible">
          {(["all", ...types] as const).map((t) => (
            <button
              key={t}
              aria-pressed={filter === t}
              onClick={() => setFilter(t)}
              className={`tap shrink-0 whitespace-nowrap rounded-full border px-4 py-0.5 text-sm lg:px-2.5 lg:text-xs ${filter === t ? "border-accent bg-accent-soft text-accent" : "border-line text-muted hover:text-fg"}`}
            >
              {t === "all" ? "Todos" : ARTIFACT_LABEL[t]}
            </button>
          ))}
        </div>
      </header>

      {artifacts.length === 0 ? (
        <Empty>Esta rodada não tem artefatos.</Empty>
      ) : (
        <div className="flex min-h-0 flex-1 flex-col xl:flex-row">
          <ul aria-label="Artefatos" className={`shrink-0 border-line p-1.5 lg:max-h-52 lg:overflow-y-auto lg:border-b xl:max-h-none xl:w-60 xl:border-b-0 xl:border-r ${selected ? "max-lg:hidden" : ""}`}>
            {visible.map((a) => {
              const isOpen = opened.has(a.id);
              const isSel = a.id === selectedId;
              return (
                <li key={a.id}>
                  <button
                    onClick={() => choose(a.id)}
                    aria-current={isSel ? "true" : undefined}
                    className={`tap flex w-full items-center gap-2 rounded-token px-2 py-1.5 text-left text-sm hover:bg-surface-2 ${isSel ? "bg-surface-2 border border-accent" : "border border-transparent"}`}
                  >
                    <span aria-hidden>{ARTIFACT_ICON[a.type]}</span>
                    <span className={`min-w-0 flex-1 truncate ${isOpen ? "text-muted" : "font-semibold"}`}><InlineMarkdown>{a.title}</InlineMarkdown></span>
                    {isOpen ? (
                      <span className="text-ok text-xs" title="Já aberto"><span aria-hidden>✓</span><span className="sr-only">já aberto</span></span>
                    ) : (
                      <span aria-hidden className="h-2 w-2 shrink-0 rounded-full bg-accent" title="Não aberto" />
                    )}
                  </button>
                </li>
              );
            })}
          </ul>
          <div className={`min-w-0 flex-1 overflow-auto p-3 lg:min-h-[16rem] ${selected ? "" : "max-lg:hidden"}`} aria-live="polite">
            {selected ? (
              <article aria-label={selected.title.replaceAll("`", "")}>
                <Button variant="ghost" className="mb-3 lg:hidden" onClick={() => choose(null)}>← Voltar à lista</Button>
                <h3 className="mb-3 font-semibold">{ARTIFACT_ICON[selected.type]} <InlineMarkdown>{selected.title}</InlineMarkdown></h3>
                <ArtifactView artifact={selected} />
              </article>
            ) : (
              <Empty>Selecione um artefato para investigar.</Empty>
            )}
          </div>
        </div>
      )}
    </section>
  );
}

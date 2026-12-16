// Painel de investigação: lista de artefatos com filtro por tipo e visualização do selecionado.
import { useMemo, useState } from "react";
import type { Artifact, ArtifactType } from "../types";
import { ARTIFACT_ICON, ARTIFACT_LABEL } from "../lib/format";
import { ArtifactView } from "./ArtifactView";
import { Empty } from "./Feedback";

interface Props {
  artifacts: Artifact[];
  opened: Set<string>;
  onOpen: (artifactId: string) => void;
}

/** Abrir um artefato chama `onOpen` (que registra no backend uma vez só). */
export function InvestigationPanel({ artifacts, opened, onOpen }: Props) {
  const [filter, setFilter] = useState<ArtifactType | "all">("all");
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const types = useMemo(() => [...new Set(artifacts.map((a) => a.type))], [artifacts]);
  const visible = filter === "all" ? artifacts : artifacts.filter((a) => a.type === filter);
  const selected = artifacts.find((a) => a.id === selectedId) ?? null;

  function select(a: Artifact) {
    setSelectedId(a.id);
    onOpen(a.id);
  }

  return (
    <section aria-label="Painel de investigação" className="flex min-w-0 flex-col rounded-token border border-line bg-surface min-h-0">
      <header className="border-b border-line p-3">
        <h2 className="font-bold">🔎 Painel de investigação</h2>
        <p className="text-xs text-muted">{opened.size} de {artifacts.length} artefatos abertos</p>
        <div role="group" aria-label="Filtrar por tipo" className="mt-2 flex flex-wrap gap-1.5">
          {(["all", ...types] as const).map((t) => (
            <button
              key={t}
              aria-pressed={filter === t}
              onClick={() => setFilter(t)}
              className={`rounded-full border px-2.5 py-0.5 text-xs ${filter === t ? "border-accent bg-accent-soft text-accent" : "border-line text-muted hover:text-fg"}`}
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
          <ul aria-label="Artefatos" className="max-h-52 xl:max-h-none xl:w-60 shrink-0 overflow-y-auto border-b xl:border-b-0 xl:border-r border-line p-1.5">
            {visible.map((a) => {
              const isOpen = opened.has(a.id);
              const isSel = a.id === selectedId;
              return (
                <li key={a.id}>
                  <button
                    onClick={() => select(a)}
                    aria-current={isSel ? "true" : undefined}
                    className={`flex w-full items-center gap-2 rounded-token px-2 py-1.5 text-left text-sm hover:bg-surface-2 ${isSel ? "bg-surface-2 border border-accent" : "border border-transparent"}`}
                  >
                    <span aria-hidden>{ARTIFACT_ICON[a.type]}</span>
                    <span className={`flex-1 truncate ${isOpen ? "text-muted" : "font-semibold"}`}>{a.title}</span>
                    {isOpen ? (
                      <span className="text-ok text-xs" title="Já aberto"><span aria-hidden>✓</span><span className="sr-only">já aberto</span></span>
                    ) : (
                      <span aria-hidden className="h-2 w-2 rounded-full bg-accent" title="Não aberto" />
                    )}
                  </button>
                </li>
              );
            })}
          </ul>
          <div className="min-h-[16rem] flex-1 overflow-auto p-3" aria-live="polite">
            {selected ? (
              <article aria-label={selected.title}>
                <h3 className="mb-3 font-semibold">{ARTIFACT_ICON[selected.type]} {selected.title}</h3>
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

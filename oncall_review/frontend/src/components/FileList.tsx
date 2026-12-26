// Navegação entre arquivos do PR, com contadores de alteração e marcações feitas.
import type { ScenarioFile } from "../types";
import { strings } from "../strings";

interface Props {
  files: ScenarioFile[];
  selectedPath: string;
  commentCounts: Map<string, number>;
  onSelect: (path: string) => void;
}

function statusBadge(status: ScenarioFile["status"]): { text: string; cls: string } {
  switch (status) {
    case "added":
      return { text: strings.addedBadge, cls: "text-ok" };
    case "deleted":
      return { text: strings.deletedBadge, cls: "text-danger" };
    case "unchanged":
      return { text: strings.unchangedBadge, cls: "text-muted" };
    default:
      return { text: strings.modifiedBadge, cls: "text-accent" };
  }
}

/** Lista de arquivos para a barra lateral no desktop e seletor rápido no celular. */
export function FileList({ files, selectedPath, commentCounts, onSelect }: Props) {
  return (
    <nav aria-label={strings.filePickerLabel} className="space-y-1">
      {files.map((file) => {
        const active = file.path === selectedPath;
        const count = commentCounts.get(file.path) ?? 0;
        const badge = statusBadge(file.status);
        return (
          <button
            key={file.path}
            type="button"
            onClick={() => onSelect(file.path)}
            aria-current={active ? "true" : undefined}
            className={`tap flex w-full items-center justify-between gap-2 rounded-token border px-3 py-2 text-left transition-colors ${
              active
                ? "border-accent bg-accent-soft text-fg"
                : "border-transparent bg-transparent text-muted hover:bg-surface-2 hover:text-fg"
            }`}
          >
            <div className="min-w-0 flex-1">
              <div className="truncate font-code text-xs font-medium text-fg">{file.path}</div>
              <div className="mt-0.5 flex items-center gap-2 font-code text-[11px]">
                <span className={badge.cls}>{badge.text}</span>
                {(file.additions > 0 || file.deletions > 0) && (
                  <span>
                    <span className="text-ok">+{file.additions}</span>{" "}
                    <span className="text-danger">-{file.deletions}</span>
                  </span>
                )}
              </div>
            </div>
            {count > 0 && (
              <span
                className="inline-flex h-5 min-w-5 shrink-0 items-center justify-center rounded-full bg-accent px-1.5 font-code text-[11px] font-bold text-on-accent"
                aria-label={`${count} marcações`}
              >
                {count}
              </span>
            )}
          </button>
        );
      })}
    </nav>
  );
}

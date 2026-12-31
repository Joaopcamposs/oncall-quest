// Painel modal ou inline com as regras públicas da nota.
import { useEffect, useRef } from "react";
import { strings } from "../strings";

interface Props {
  open: boolean;
  onClose: () => void;
}

/** Modal acessível com foco preso e fechamento por Esc para consultar a conta da nota. */
export function ScoringRulesModal({ open, onClose }: Props) {
  const closeRef = useRef<HTMLButtonElement>(null);
  const dialogRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const prev = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    closeRef.current?.focus();

    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        onClose();
        return;
      }
      if (event.key === "Tab" && dialogRef.current) {
        const focusables = dialogRef.current.querySelectorAll<HTMLElement>(
          'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])',
        );
        if (focusables.length === 0) return;
        const first = focusables[0]!;
        const last = focusables[focusables.length - 1]!;
        if (event.shiftKey && document.activeElement === first) {
          event.preventDefault();
          last.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault();
          first.focus();
        }
      }
    };
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
      prev?.focus();
    };
  }, [open, onClose]);

  if (!open) return null;

  const r = strings.rulesItems;
  const rows: Array<[string, string]> = [
    [r.full, r.fullValue],
    [r.wrongCat, r.wrongCatValue],
    [r.missed, r.missedValue],
    [r.falsePositive, r.falsePositiveValue],
    [r.minorNote, r.minorNoteValue],
    [r.dupAccepted, r.dupAcceptedValue],
    [r.dupWrong, r.dupWrongValue],
    [r.approveSevere, r.approveSevereValue],
  ];

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/60 p-0 sm:items-center sm:p-4">
      <div className="absolute inset-0" onClick={onClose} aria-hidden />
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="rules-dialog-title"
        className="relative max-h-[90dvh] w-full max-w-lg overflow-y-auto rounded-t-token border border-line bg-surface p-5 shadow-token sm:rounded-token"
      >
        <div className="mb-4 flex items-center justify-between gap-2">
          <h2 id="rules-dialog-title" className="text-base font-bold text-accent">
            {strings.rulesTitle}
          </h2>
          <button
            ref={closeRef}
            type="button"
            onClick={onClose}
            aria-label={strings.rulesClose}
            className="tap rounded-token border border-line bg-surface-2 px-3 py-1.5 font-code text-xs hover:border-accent"
          >
            Fechar
          </button>
        </div>
        <dl className="divide-y divide-line border-y border-line text-sm">
          {rows.map(([label, value]) => (
            <div key={label} className="flex items-start justify-between gap-4 py-2.5">
              <dt className="text-fg">{label}</dt>
              <dd className="shrink-0 font-code text-xs text-muted">{value}</dd>
            </div>
          ))}
        </dl>
        <p className="mt-3 text-xs leading-relaxed text-fg">{r.tolerance}</p>
        <p className="mt-2 text-xs text-muted">{r.cap}</p>
        <p className="mt-1 font-code text-xs text-fg">{r.grades}</p>
      </div>
    </div>
  );
}

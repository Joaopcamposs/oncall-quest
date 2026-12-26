// Painel de marcação: sobe de baixo no celular (respeitando visualViewport) e centraliza no desktop.
import { useEffect, useRef, useState } from "react";
import type { CategoryDefinition, LineRef, ReviewCommentInput } from "../types";
import { strings } from "../strings";

interface Props {
  open: boolean;
  lineRef: LineRef | null;
  lineContent: string;
  existing: ReviewCommentInput | null;
  categories: CategoryDefinition[];
  limitReached: boolean;
  onSave: (comment: ReviewCommentInput) => void;
  onDelete: (lineRef: LineRef) => void;
  onClose: () => void;
}

/** Diálogo acessível com foco preso, Esc para fechar e adaptação ao teclado virtual. */
export function CommentSheet({
  open,
  lineRef,
  lineContent,
  existing,
  categories,
  limitReached,
  onSave,
  onDelete,
  onClose,
}: Props) {
  const [category, setCategory] = useState(existing?.category ?? "");
  const [note, setNote] = useState(existing?.note ?? "");
  const [viewportStyle, setViewportStyle] = useState<{ bottom: number; maxHeight: string }>({
    bottom: 0,
    maxHeight: "75dvh",
  });

  const dialogRef = useRef<HTMLDivElement>(null);
  const selectRef = useRef<HTMLSelectElement>(null);

  // Adapta altura e posição quando o teclado virtual abre no celular.
  useEffect(() => {
    if (!open) return;
    const vv = window.visualViewport;
    if (!vv) return;
    const update = () => {
      const keyboardOffset = Math.max(0, window.innerHeight - (vv.height + vv.offsetTop));
      setViewportStyle({
        bottom: keyboardOffset,
        maxHeight: `${Math.max(240, Math.floor(vv.height * 0.78))}px`,
      });
    };
    update();
    vv.addEventListener("resize", update);
    vv.addEventListener("scroll", update);
    return () => {
      vv.removeEventListener("resize", update);
      vv.removeEventListener("scroll", update);
    };
  }, [open]);

  // Foco inicial, foco preso e Esc para fechar.
  useEffect(() => {
    if (!open) return;
    const timer = window.setTimeout(() => selectRef.current?.focus(), 20);

    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        onClose();
        return;
      }
      if (event.key === "Tab" && dialogRef.current) {
        const focusables = dialogRef.current.querySelectorAll<HTMLElement>(
          'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])',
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
      window.clearTimeout(timer);
      window.removeEventListener("keydown", onKey);
    };
  }, [open, onClose]);

  if (!open || !lineRef) return null;

  const selectedCat = categories.find((c) => c.id === category);
  const blockedByLimit = !existing && limitReached;
  const sideLabel =
    lineRef.side === "old" ? strings.commentDialog.lineSideOld : strings.commentDialog.lineSideNew;

  return (
    <div
      className="fixed inset-x-0 z-50 flex items-end justify-center lg:inset-0 lg:items-center lg:bg-black/55 lg:p-4"
      style={{ top: 0, bottom: `${viewportStyle.bottom}px` }}
    >
      <div className="absolute inset-0 bg-black/45 lg:bg-transparent" onClick={onClose} aria-hidden />
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="comment-sheet-title"
        style={{ maxHeight: viewportStyle.maxHeight }}
        className="relative flex w-full max-w-lg flex-col overflow-hidden rounded-t-token border border-line bg-surface shadow-token lg:rounded-token"
      >
        <div className="flex items-start justify-between gap-2 border-b border-line px-4 py-3">
          <div className="min-w-0">
            <h2 id="comment-sheet-title" className="text-sm font-bold text-accent">
              {existing ? strings.commentDialog.editTitle : strings.commentDialog.newTitle}
            </h2>
            <p className="mt-0.5 truncate font-code text-xs text-muted">
              {lineRef.file}:{lineRef.line} ({sideLabel})
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label={strings.commentDialog.closeAria}
            className="tap rounded-token px-2.5 py-1 font-code text-sm text-muted hover:bg-surface-2 hover:text-fg"
          >
            ✕
          </button>
        </div>

        <form
          className="flex flex-1 flex-col gap-3 overflow-y-auto p-4"
          onSubmit={(event) => {
            event.preventDefault();
            if (!category || blockedByLimit) return;
            onSave({
              file: lineRef.file,
              side: lineRef.side,
              line: lineRef.line,
              category,
              note: note.trim(),
            });
          }}
        >
          <pre className="overflow-x-auto whitespace-pre-wrap break-words rounded-token bg-surface-2 px-3 py-2 font-code text-xs text-fg">
            {lineContent.trim() || " "}
          </pre>

          {blockedByLimit ? (
            <p className="rounded-token border border-warn bg-warn-soft p-3 text-xs text-warn">
              {strings.commentDialog.limitReached}
            </p>
          ) : (
            <>
              <div>
                <label
                  htmlFor="comment-category"
                  className="mb-1 block font-code text-xs font-medium text-fg"
                >
                  {strings.commentDialog.categoryLabel}
                </label>
                <select
                  id="comment-category"
                  ref={selectRef}
                  required
                  value={category}
                  onChange={(event) => setCategory(event.target.value)}
                  className="tap w-full rounded-token border border-line bg-surface-2 px-3 py-2.5 text-sm text-fg"
                >
                  <option value="">{strings.commentDialog.categoryPlaceholder}</option>
                  {categories.map((cat) => (
                    <option key={cat.id} value={cat.id}>
                      {cat.label}
                    </option>
                  ))}
                </select>
                {selectedCat && (
                  <p className="mt-2 rounded-token bg-surface-2 px-3 py-2 text-xs leading-relaxed text-muted">
                    {selectedCat.description}
                  </p>
                )}
              </div>

              <div>
                <label
                  htmlFor="comment-note"
                  className="mb-1 block font-code text-xs font-medium text-fg"
                >
                  {strings.commentDialog.noteLabel}
                </label>
                <textarea
                  id="comment-note"
                  rows={2}
                  maxLength={1000}
                  value={note}
                  onChange={(event) => setNote(event.target.value)}
                  placeholder={strings.commentDialog.notePlaceholder}
                  className="w-full resize-none rounded-token border border-line bg-surface-2 px-3 py-2 text-sm text-fg placeholder:text-muted"
                />
                <p className="mt-1 text-[11px] text-muted">{strings.commentDialog.noteHint}</p>
              </div>
            </>
          )}

          <div className="mt-1 flex flex-wrap items-center justify-between gap-2 border-t border-line pt-3">
            <div>
              {existing && (
                <button
                  type="button"
                  onClick={() => onDelete(lineRef)}
                  className="tap rounded-token border border-danger px-3 py-2 font-code text-xs text-danger hover:bg-danger-soft"
                >
                  {strings.commentDialog.remove}
                </button>
              )}
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={onClose}
                className="tap rounded-token border border-line bg-surface-2 px-3 py-2 font-code text-xs hover:border-accent"
              >
                {strings.commentDialog.cancel}
              </button>
              {!blockedByLimit && (
                <button
                  type="submit"
                  disabled={!category}
                  className="tap rounded-token bg-accent px-4 py-2 font-code text-xs font-bold text-on-accent disabled:cursor-not-allowed disabled:opacity-50"
                >
                  {strings.commentDialog.save}
                </button>
              )}
            </div>
          </div>
        </form>
      </div>
    </div>
  );
}

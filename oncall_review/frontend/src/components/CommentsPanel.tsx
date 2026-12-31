// Painel lateral (ou aba no celular) com marcações, veredito e confirmação de envio.
import { useMemo, useState } from "react";
import type { CategoryDefinition, LineRef, ReviewCommentInput, Verdict } from "../types";
import { lineKey } from "../lib/diff";
import { strings } from "../strings";

interface Props {
  categories: CategoryDefinition[];
  comments: ReviewCommentInput[];
  verdict: Verdict;
  maxComments: number;
  submitting: boolean;
  submitError: string | null;
  onVerdictChange: (verdict: Verdict) => void;
  onJumpToLine: (lineRef: LineRef) => void;
  onEditComment: (comment: ReviewCommentInput) => void;
  onRemoveComment: (lineRef: LineRef) => void;
  onSubmit: () => void;
  onOpenRules: () => void;
}

/** Lista de marcações do jogador e controle de veredito / envio único. */
export function CommentsPanel({
  categories,
  comments,
  verdict,
  maxComments,
  submitting,
  submitError,
  onVerdictChange,
  onJumpToLine,
  onEditComment,
  onRemoveComment,
  onSubmit,
  onOpenRules,
}: Props) {
  const [confirming, setConfirming] = useState(false);

  const labelById = useMemo(() => {
    const map = new Map<string, string>();
    for (const c of categories) map.set(c.id, c.label);
    return map;
  }, [categories]);

  return (
    <aside className="space-y-4">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-sm font-bold text-fg">
          {strings.commentsPanel.title}{" "}
          <span className="font-code text-xs text-muted">
            ({comments.length}/{maxComments})
          </span>
        </h2>
        <button
          type="button"
          onClick={onOpenRules}
          className="tap rounded-token px-2 py-1 font-code text-xs text-accent hover:underline"
        >
          {strings.rulesToggle}
        </button>
      </div>

      {comments.length === 0 ? (
        <p className="rounded-token border border-dashed border-line p-3 text-xs leading-relaxed text-muted">
          {strings.commentsPanel.empty}
        </p>
      ) : (
        <ul className="divide-y divide-line rounded-token border border-line bg-surface">
          {comments.map((comment) => {
            const ref: LineRef = { file: comment.file, side: comment.side, line: comment.line };
            return (
              <li key={lineKey(comment.file, comment.side, comment.line)} className="p-3">
                <div className="flex items-start justify-between gap-2">
                  <button
                    type="button"
                    onClick={() => onJumpToLine(ref)}
                    className="min-w-0 truncate text-left font-code text-xs font-medium text-accent hover:underline"
                  >
                    {comment.file}:{comment.line}
                  </button>
                  <span className="shrink-0 font-code text-[10px] text-muted">
                    {comment.side === "old" ? "removida" : "nova"}
                  </span>
                </div>
                <div className="mt-1 font-code text-[11px] font-bold text-fg">
                  {labelById.get(comment.category) ?? comment.category}
                </div>
                {comment.note && (
                  <p className="mt-1 break-words text-xs text-muted">{comment.note}</p>
                )}
                <div className="mt-2 flex items-center gap-3">
                  <button
                    type="button"
                    onClick={() => onEditComment(comment)}
                    className="tap font-code text-[11px] text-muted hover:text-fg hover:underline"
                  >
                    {strings.commentsPanel.edit}
                  </button>
                  <button
                    type="button"
                    onClick={() => onRemoveComment(ref)}
                    className="tap font-code text-[11px] text-danger hover:underline"
                  >
                    {strings.commentsPanel.remove}
                  </button>
                </div>
              </li>
            );
          })}
        </ul>
      )}

      <div className="space-y-2 border-t border-line pt-4">
        <fieldset className="space-y-2">
          <legend className="font-code text-xs font-bold text-fg">
            {strings.commentsPanel.verdictLabel}
          </legend>
          {(["request_changes", "approve"] as const).map((option) => (
            <label
              key={option}
              className={`tap flex cursor-pointer items-center gap-2.5 rounded-token border px-3 py-2 text-xs transition-colors ${
                verdict === option
                  ? "border-accent bg-accent-soft text-fg"
                  : "border-line bg-surface text-muted hover:border-accent"
              }`}
            >
              <input
                type="radio"
                name="verdict"
                value={option}
                checked={verdict === option}
                onChange={() => onVerdictChange(option)}
                className="accent-[var(--color-accent)]"
              />
              <span className="font-code font-medium">{strings.verdict[option]}</span>
            </label>
          ))}
        </fieldset>

        {submitError && (
          <p role="alert" className="rounded-token border border-danger bg-danger-soft p-2.5 text-xs text-danger">
            {submitError}
          </p>
        )}

        {!confirming ? (
          <button
            type="button"
            disabled={submitting}
            onClick={() => setConfirming(true)}
            className="tap w-full rounded-token bg-accent px-4 py-2.5 font-code text-xs font-bold text-on-accent hover:opacity-95 disabled:opacity-60"
          >
            {submitting ? strings.commentsPanel.submitting : strings.commentsPanel.submitCta}
          </button>
        ) : (
          <div className="space-y-2 rounded-token border border-accent bg-surface-2 p-3">
            <p className="font-code text-xs font-bold text-fg">
              {strings.commentsPanel.submitConfirmTitle}
            </p>
            <p className="text-xs text-muted">
              {comments.length === 0
                ? strings.commentsPanel.submitConfirmZeroBody
                : strings.commentsPanel.submitConfirmBody}
            </p>
            <div className="flex items-center gap-2 pt-1">
              <button
                type="button"
                disabled={submitting}
                onClick={() => {
                  setConfirming(false);
                  onSubmit();
                }}
                className="tap flex-1 rounded-token bg-accent px-3 py-2 font-code text-xs font-bold text-on-accent disabled:opacity-60"
              >
                {strings.commentsPanel.submitConfirmAction}
              </button>
              <button
                type="button"
                disabled={submitting}
                onClick={() => setConfirming(false)}
                className="tap rounded-token border border-line bg-surface px-3 py-2 font-code text-xs hover:border-accent"
              >
                {strings.commentsPanel.submitCancel}
              </button>
            </div>
          </div>
        )}
      </div>
    </aside>
  );
}

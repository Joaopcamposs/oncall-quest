// Visualizador de diff unificado e arquivo inteiro com Shiki (só Python) e foco por teclado.
import { Fragment, useEffect, useMemo, useRef, useState } from "react";
import type { ThemedToken } from "shiki/core";
import { diffLineRef, diffNewLinesForFile, lineKey } from "../lib/diff";
import { highlightLines, tokenStyle } from "../lib/highlight";
import { Markdown } from "./Markdown";
import type {
  CategoryDefinition,
  CommentEvaluation,
  IssueResult,
  LineRef,
  ReviewCommentInput,
  ScenarioFile,
} from "../types";
import { strings } from "../strings";

interface Props {
  file: ScenarioFile;
  categories: CategoryDefinition[];
  comments: ReviewCommentInput[];
  selectedLineKey: string | null;
  focusLineKey: string | null;
  readOnly?: boolean;
  resultIssues?: IssueResult[];
  resultComments?: CommentEvaluation[];
  onSelectLine?: (lineRef: LineRef, content: string, trigger: HTMLElement | null) => void;
}

function TokenizedCode({ tokens, fallback }: { tokens: ThemedToken[] | undefined; fallback: string }) {
  if (!tokens || tokens.length === 0) {
    return <>{fallback || " "}</>;
  }
  return (
    <>
      {tokens.map((tok, idx) => (
        <span key={idx} className="shiki-tok" style={tokenStyle(tok)}>
          {tok.content}
        </span>
      ))}
    </>
  );
}

/** Exibe o diff do arquivo (padrão) ou o arquivo inteiro, com alternância quebra/rolagem no celular. */
export function DiffViewer({
  file,
  categories,
  comments,
  selectedLineKey,
  focusLineKey,
  readOnly = false,
  resultIssues,
  resultComments,
  onSelectLine,
}: Props) {
  const isMarkdownDoc = file.status === "unchanged" && file.language === "markdown";
  const [mode, setMode] = useState<"diff" | "full">(
    file.status === "unchanged" ? "full" : "diff",
  );
  const [mdView, setMdView] = useState<"rendered" | "source">("rendered");
  // Padrão no celular: quebra em espaços com recuo; botão alterna para rolagem horizontal.
  const [wrap, setWrap] = useState<boolean>(true);
  const [tokenState, setTokenState] = useState<{
    path: string;
    head: ThemedToken[][];
    removed: ThemedToken[][];
  }>({ path: "", head: [], removed: [] });
  const lineRefs = useRef<Map<string, HTMLTableRowElement>>(new Map());

  const removedData = useMemo(() => {
    const lines: string[] = [];
    const indexByOldLine = new Map<number, number>();
    for (const hunk of file.hunks) {
      for (const line of hunk.lines) {
        if (line.kind === "removed" && line.old_line !== null) {
          indexByOldLine.set(line.old_line, lines.length);
          lines.push(line.content);
        }
      }
    }
    return { joined: lines.join("\n"), indexByOldLine };
  }, [file.hunks]);

  useEffect(() => {
    let cancelled = false;
    const headPromise = file.head_content
      ? highlightLines(file.head_content, file.language, `head:${file.path}`).catch(() => [])
      : Promise.resolve<ThemedToken[][]>([]);
    const removedPromise = removedData.joined
      ? highlightLines(removedData.joined, file.language, `removed:${file.path}`).catch(() => [])
      : Promise.resolve<ThemedToken[][]>([]);

    Promise.all([headPromise, removedPromise]).then(([head, removed]) => {
      if (!cancelled) {
        setTokenState({ path: file.path, head, removed });
      }
    });
    return () => {
      cancelled = true;
    };
  }, [file.path, file.language, file.head_content, removedData.joined]);

  const headTokens = tokenState.path === file.path ? tokenState.head : [];
  const removedTokens = tokenState.path === file.path ? tokenState.removed : [];

  useEffect(() => {
    if (!focusLineKey) return;
    const row = lineRefs.current.get(focusLineKey);
    if (row) {
      row.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  }, [focusLineKey, mode]);

  const categoryLabel = useMemo(() => {
    const map = new Map<string, string>();
    for (const cat of categories) map.set(cat.id, cat.label);
    return map;
  }, [categories]);

  const commentByKey = useMemo(() => {
    const map = new Map<string, ReviewCommentInput>();
    for (const c of comments) map.set(lineKey(c.file, c.side, c.line), c);
    return map;
  }, [comments]);

  const evalByKey = useMemo(() => {
    const map = new Map<string, CommentEvaluation>();
    if (!resultComments) return map;
    for (const item of resultComments) map.set(lineKey(item.file, item.side, item.line), item);
    return map;
  }, [resultComments]);

  const missedIssueByKey = useMemo(() => {
    const map = new Map<string, IssueResult>();
    if (!resultIssues) return map;
    for (const issue of resultIssues) {
      if (issue.status === "missed") {
        map.set(lineKey(issue.primary_line.file, issue.primary_line.side, issue.primary_line.line), issue);
      }
    }
    return map;
  }, [resultIssues]);

  const diffNewLines = useMemo(() => diffNewLinesForFile(file), [file]);
  const fullLines = useMemo(
    () => (file.head_content ? file.head_content.split("\n") : []),
    [file.head_content],
  );

  return (
    <section className="overflow-hidden rounded-token border border-line bg-surface">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line bg-surface-2 px-3 py-2">
        <div className="flex min-w-0 items-center gap-2">
          <span className="truncate font-code text-xs font-bold text-fg">{file.path}</span>
          {(file.additions > 0 || file.deletions > 0) && (
            <span className="shrink-0 font-code text-[11px]">
              <span className="text-ok">+{file.additions}</span>{" "}
              <span className="text-danger">-{file.deletions}</span>
            </span>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          {isMarkdownDoc && (
            <div className="inline-flex rounded-token border border-line bg-surface p-0.5" role="group">
              <button
                type="button"
                onClick={() => setMdView("rendered")}
                className={`tap rounded-[6px] px-2.5 py-1 font-code text-[11px] ${
                  mdView === "rendered" ? "bg-accent font-bold text-on-accent" : "text-muted hover:text-fg"
                }`}
              >
                {strings.viewMode.rendered}
              </button>
              <button
                type="button"
                onClick={() => setMdView("source")}
                className={`tap rounded-[6px] px-2.5 py-1 font-code text-[11px] ${
                  mdView === "source" ? "bg-accent font-bold text-on-accent" : "text-muted hover:text-fg"
                }`}
              >
                {strings.viewMode.source}
              </button>
            </div>
          )}
          {file.status !== "unchanged" && (
            <div className="inline-flex rounded-token border border-line bg-surface p-0.5" role="group">
              <button
                type="button"
                onClick={() => setMode("diff")}
                className={`tap rounded-[6px] px-2.5 py-1 font-code text-[11px] ${
                  mode === "diff" ? "bg-accent font-bold text-on-accent" : "text-muted hover:text-fg"
                }`}
              >
                {strings.viewMode.diff}
              </button>
              <button
                type="button"
                onClick={() => setMode("full")}
                className={`tap rounded-[6px] px-2.5 py-1 font-code text-[11px] ${
                  mode === "full" ? "bg-accent font-bold text-on-accent" : "text-muted hover:text-fg"
                }`}
              >
                {strings.viewMode.full}
              </button>
            </div>
          )}
          {!(isMarkdownDoc && mdView === "rendered") && (
            <button
              type="button"
              onClick={() => setWrap((prev) => !prev)}
              className="tap rounded-token border border-line bg-surface px-2.5 py-1 font-code text-[11px] text-muted hover:border-accent hover:text-fg"
            >
              {wrap ? strings.wrapMode.scroll : strings.wrapMode.wrap}
            </button>
          )}
        </div>
      </div>

      {file.status === "unchanged" && (
        <p className="border-b border-line bg-surface px-3 py-2 text-xs text-muted">
          {strings.unchangedNotice}
        </p>
      )}
      {mode === "full" && file.status !== "unchanged" && !readOnly && (
        <p className="border-b border-line bg-surface px-3 py-2 text-xs text-muted">
          {strings.fullFileLegend}
        </p>
      )}

      {isMarkdownDoc && mdView === "rendered" ? (
        <div className="p-4 sm:p-5">
          <Markdown>{file.head_content}</Markdown>
        </div>
      ) : (
      <div className={`overflow-x-auto ${wrap ? "diff-wrap" : "diff-scroll"}`}>
        {mode === "diff" && file.hunks.length > 0 ? (
          <table className="diff-table">
            <colgroup>
              <col className="diff-col-gutter" />
              <col className="diff-col-prefix" />
              <col className="diff-col-code" />
            </colgroup>
            <tbody>
              {file.hunks.map((hunk, hunkIdx) => (
                <tr key={`hunk-${hunkIdx}`} className="bg-surface-2">
                  <td colSpan={3} className="border-y border-line px-3 py-1 font-code text-[11px] text-muted">
                    @@ -{hunk.old_start},{hunk.old_count} +{hunk.new_start},{hunk.new_count} @@
                  </td>
                </tr>
              )).flatMap((headerRow, hunkIdx) => {
                const hunk = file.hunks[hunkIdx]!;
                const rows = hunk.lines.map((line, lineIdx) => {
                  const ref = diffLineRef(file.path, line);
                  const key = lineKey(ref.file, ref.side, ref.line);
                  const comment = commentByKey.get(key);
                  const evaluation = evalByKey.get(key);
                  const missed = missedIssueByKey.get(key);
                  const isSelected = selectedLineKey === key;

                  let tokens: ThemedToken[] | undefined;
                  if (line.kind === "removed" && line.old_line !== null) {
                    const idx = removedData.indexByOldLine.get(line.old_line);
                    tokens = idx !== undefined ? removedTokens[idx] : undefined;
                  } else if (line.new_line !== null) {
                    tokens = headTokens[line.new_line - 1];
                  }

                  const rowKindClass = isSelected
                    ? "diff-row-selected"
                    : line.kind === "added"
                      ? "diff-row-added"
                      : line.kind === "removed"
                        ? "diff-row-removed"
                        : "";
                  const prefix = line.kind === "added" ? "+" : line.kind === "removed" ? "-" : " ";
                  const prefixClass =
                    line.kind === "added"
                      ? "text-ok"
                      : line.kind === "removed"
                        ? "text-danger"
                        : "text-muted";

                  const handleActivate = (target: HTMLElement) => {
                    if (readOnly || !onSelectLine) return;
                    if (window.innerWidth < 1024) {
                      target.scrollIntoView({ behavior: "smooth", block: "center" });
                    }
                    onSelectLine(ref, line.content, target);
                  };

                  const lineLabel = `${ref.file}, linha ${ref.line}, ${
                    line.kind === "removed" ? "removida" : line.kind === "added" ? "adicionada" : "contexto"
                  }${comment ? `, marcada como ${categoryLabel.get(comment.category) ?? comment.category}` : ""}`;

                  return (
                    <Fragment key={`${key}-${lineIdx}`}>
                      <tr
                        ref={(el) => {
                          if (el) lineRefs.current.set(key, el);
                          else lineRefs.current.delete(key);
                        }}
                        tabIndex={readOnly ? undefined : 0}
                        role={readOnly ? undefined : "button"}
                        aria-label={readOnly ? undefined : lineLabel}
                        onClick={
                          readOnly ? undefined : (event) => handleActivate(event.currentTarget)
                        }
                        onKeyDown={
                          readOnly
                            ? undefined
                            : (event) => {
                                if (event.key === "Enter" || event.key === " ") {
                                  event.preventDefault();
                                  handleActivate(event.currentTarget);
                                }
                              }
                        }
                        className={`diff-row ${rowKindClass} ${readOnly ? "" : "diff-row-commentable cursor-pointer"}`}
                      >
                        <td className="diff-gutter diff-cell-pad px-1 py-0.5 text-[11px]">
                          <span className="inline-block w-5 text-right opacity-70">
                            {line.old_line ?? ""}
                          </span>
                          <span className="ml-0.5 inline-block w-5 text-right">
                            {line.new_line ?? ""}
                          </span>
                        </td>
                        <td className={`diff-cell-pad select-none pl-1 pr-0.5 align-top font-code ${prefixClass}`}>
                          {prefix}
                        </td>
                        <td className="diff-code diff-cell-pad py-0.5 align-top">
                          <TokenizedCode tokens={tokens} fallback={line.content} />
                          {comment && !evaluation && (
                            <span className="ml-2 inline-flex items-center rounded-full border border-accent bg-accent-soft px-2 py-0.5 align-middle font-code text-[10px] font-bold text-accent">
                              {categoryLabel.get(comment.category) ?? comment.category}
                            </span>
                          )}
                        </td>
                      </tr>
                      {evaluation && (
                        <tr key={`eval-${key}`}>
                          <td colSpan={3} className="border-y border-line bg-surface-2 px-3 py-2 font-ui text-xs">
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <span
                                className={`font-code font-bold ${
                                  evaluation.outcome === "hit"
                                    ? "text-ok"
                                    : evaluation.outcome === "wrong_category"
                                      ? "text-warn"
                                      : evaluation.outcome === "minor_note" ||
                                          evaluation.outcome === "duplicate_accepted"
                                        ? "text-muted"
                                        : "text-danger"
                                }`}
                              >
                                {strings.result.outcomeLabel[evaluation.outcome]} ·{" "}
                                {categoryLabel.get(evaluation.category) ?? evaluation.category}
                              </span>
                              <span className="font-code text-xs text-fg">
                                {evaluation.points_delta > 0 ? `+${evaluation.points_delta}` : evaluation.points_delta} pts
                              </span>
                            </div>
                            <p className="mt-1 text-muted">{evaluation.explanation}</p>
                            {evaluation.note && (
                              <p className="mt-1 text-fg">
                                <span className="font-code text-[11px] text-muted">{strings.result.yourNote}:</span>{" "}
                                {evaluation.note}
                              </p>
                            )}
                          </td>
                        </tr>
                      )}
                      {missed && (
                        <tr key={`missed-${missed.id}`}>
                          <td colSpan={3} className="border-y border-danger bg-danger-soft px-3 py-2 font-ui text-xs">
                            <div className="font-code font-bold text-danger">
                              {strings.result.issueStatus.missed}: {missed.title} (0 / {missed.weight} pts)
                            </div>
                            <p className="mt-1 text-fg">{missed.explanation}</p>
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  );
                });
                return [headerRow, ...rows];
              })}
            </tbody>
          </table>
        ) : (
          <table className="diff-table">
            <colgroup>
              <col className="diff-col-gutter" />
              <col className="diff-col-code" />
            </colgroup>
            <tbody>
              {fullLines.map((content, idx) => {
                const lineNum = idx + 1;
                const isCommentable = !readOnly && diffNewLines.has(lineNum);
                const ref: LineRef = { file: file.path, side: "new", line: lineNum };
                const key = lineKey(ref.file, ref.side, ref.line);
                const comment = commentByKey.get(key);
                const isSelected = selectedLineKey === key;

                const handleActivate = (target: HTMLElement) => {
                  if (!isCommentable || !onSelectLine) return;
                  if (window.innerWidth < 1024) {
                    target.scrollIntoView({ behavior: "smooth", block: "center" });
                  }
                  onSelectLine(ref, content, target);
                };

                return (
                  <tr
                    key={`full-${lineNum}`}
                    ref={(el) => {
                      if (el) lineRefs.current.set(key, el);
                      else lineRefs.current.delete(key);
                    }}
                    tabIndex={isCommentable ? 0 : undefined}
                    role={isCommentable ? "button" : undefined}
                    aria-label={isCommentable ? `${file.path}, linha ${lineNum}` : undefined}
                    onClick={isCommentable ? (event) => handleActivate(event.currentTarget) : undefined}
                    onKeyDown={
                      isCommentable
                        ? (event) => {
                            if (event.key === "Enter" || event.key === " ") {
                              event.preventDefault();
                              handleActivate(event.currentTarget);
                            }
                          }
                        : undefined
                    }
                    className={`diff-row ${isSelected ? "diff-row-selected" : ""} ${
                      isCommentable
                        ? "diff-row-commentable cursor-pointer border-l-2 border-l-accent"
                        : ""
                    }`}
                  >
                    <td className="diff-gutter diff-cell-pad px-2 py-0.5 text-[11px]">
                      {lineNum}
                    </td>
                    <td className="diff-code diff-cell-pad py-0.5 align-top">
                      <TokenizedCode tokens={headTokens[idx]} fallback={content} />
                      {comment && (
                        <span className="ml-2 inline-flex items-center rounded-full border border-accent bg-accent-soft px-2 py-0.5 align-middle font-code text-[10px] font-bold text-accent">
                          {categoryLabel.get(comment.category) ?? comment.category}
                        </span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </div>
      )}
    </section>
  );
}

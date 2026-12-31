// Tela de resultado pós-envio: nota, conceito, contas, problemas, extras e diff anotado.
import { useMemo, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import type { CategoryDefinition, LineRef, ReviewResult, ScenarioFile } from "../types";
import { lineKey } from "../lib/diff";
import { strings } from "../strings";
import { DiffViewer } from "./DiffViewer";

interface Props {
  result: ReviewResult;
  files: ScenarioFile[];
  categories: CategoryDefinition[];
  startingRetry: boolean;
  onRetry: () => void;
  deleteControl?: ReactNode;
}

function gradeTone(grade: ReviewResult["grade"]): { text: string; tone: string } {
  switch (grade) {
    case "S":
      return { text: strings.result.toneS, tone: "border-ok text-ok bg-ok-soft" };
    case "A":
      return { text: strings.result.toneA, tone: "border-ok text-ok bg-ok-soft" };
    case "B":
      return { text: strings.result.toneB, tone: "border-warn text-warn bg-warn-soft" };
    default:
      return { text: strings.result.toneC, tone: "border-danger text-danger bg-danger-soft" };
  }
}

/** Exibe o balanço completo da revisão após o envio único. */
export function ResultView({
  result,
  files,
  categories,
  startingRetry,
  onRetry,
  deleteControl,
}: Props) {
  const [selectedFile, setSelectedFile] = useState(files[0]?.path ?? "");
  const [focusLineKey, setFocusLineKey] = useState<string | null>(null);

  const labelById = useMemo(() => {
    const map = new Map<string, string>();
    for (const c of categories) map.set(c.id, c.label);
    return map;
  }, [categories]);

  const activeFile = files.find((f) => f.path === selectedFile) ?? files[0];
  const gradeInfo = gradeTone(result.grade);
  const extraComments = result.comments.filter((c) => c.outcome !== "hit" && c.outcome !== "wrong_category");

  const jumpTo = (ref: LineRef) => {
    setSelectedFile(ref.file);
    setFocusLineKey(lineKey(ref.file, ref.side, ref.line));
    document.getElementById("annotated-diff")?.scrollIntoView({ behavior: "smooth" });
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6 p-3 sm:p-6">
      <section className="rounded-token border border-line bg-surface p-5">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="min-w-0">
            <p className="font-code text-xs text-muted">{strings.result.verdictLabel}: {strings.verdict[result.verdict]}</p>
            <p className="mt-2 max-w-xl text-sm text-fg">{gradeInfo.text}</p>
            {result.breakdown.approved_with_severe && (
              <p className="mt-2 font-code text-xs text-danger">
                {strings.result.approvedSevereWarning}
              </p>
            )}
          </div>
          <div className="flex items-center gap-4">
            <div className="text-right">
              <div className="font-code text-[11px] text-muted">{strings.result.scoreLabel}</div>
              <div className="font-code text-4xl font-bold text-accent">{result.score}</div>
            </div>
            <div
              className={`flex h-16 w-16 items-center justify-center rounded-token border-2 font-code text-3xl font-bold ${gradeInfo.tone}`}
              aria-label={`${strings.result.gradeLabel} ${result.grade}`}
            >
              {result.grade}
            </div>
          </div>
        </div>

        <div className="mt-5 flex flex-wrap gap-2">
          <button
            type="button"
            disabled={startingRetry}
            onClick={onRetry}
            className="tap rounded-token bg-accent px-4 py-2 font-code text-xs font-bold text-on-accent disabled:opacity-60"
          >
            {startingRetry ? strings.starting : strings.result.tryAgain}
          </button>
          <Link
            to="/"
            className="tap inline-flex items-center rounded-token border border-line bg-surface-2 px-4 py-2 font-code text-xs hover:border-accent"
          >
            {strings.result.reviewAnother}
          </Link>
          {deleteControl}
        </div>
      </section>

      <section className="rounded-token border border-line bg-surface p-5">
        <h2 className="mb-3 text-base font-bold text-fg">{strings.result.breakdownTitle}</h2>
        <dl className="divide-y divide-line border-y border-line text-sm">
          <div className="flex justify-between gap-4 py-2">
            <dt className="text-muted">{strings.result.breakdownIssues}</dt>
            <dd className="font-code text-ok">+{result.breakdown.issues_earned}</dd>
          </div>
          <div className="flex justify-between gap-4 py-2">
            <dt className="text-muted">{strings.result.breakdownFalsePositives}</dt>
            <dd className="font-code text-danger">{result.breakdown.false_positive_penalties}</dd>
          </div>
          <div className="flex justify-between gap-4 py-2">
            <dt className="text-muted">{strings.result.breakdownDuplicates}</dt>
            <dd className="font-code text-danger">{result.breakdown.duplicate_penalties}</dd>
          </div>
          <div className="flex justify-between gap-4 py-2">
            <dt className="text-muted">{strings.result.breakdownVerdict}</dt>
            <dd className="font-code text-danger">{result.breakdown.verdict_penalty}</dd>
          </div>
          <div className="flex justify-between gap-4 py-2">
            <dt className="text-muted">{strings.result.breakdownRaw}</dt>
            <dd className="font-code text-fg">{result.breakdown.raw_score}</dd>
          </div>
          <div className="flex justify-between gap-4 py-2 font-bold">
            <dt className="text-fg">{strings.result.breakdownFinal}</dt>
            <dd className="font-code text-accent">{result.breakdown.final_score}</dd>
          </div>
        </dl>
      </section>

      <section className="space-y-3">
        <h2 className="text-base font-bold text-fg">{strings.result.issuesTitle}</h2>
        <div className="space-y-3">
          {result.issues.map((issue) => {
            const statusCls =
              issue.status === "hit"
                ? "border-ok text-ok bg-ok-soft"
                : issue.status === "wrong_category"
                  ? "border-warn text-warn bg-warn-soft"
                  : "border-danger text-danger bg-danger-soft";
            const targetRef = issue.matched_line ?? issue.primary_line;
            return (
              <article key={issue.id} className="rounded-token border border-line bg-surface p-4">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className={`inline-flex rounded-full border px-2 py-0.5 font-code text-[11px] font-bold ${statusCls}`}>
                        {strings.result.issueStatus[issue.status]}
                      </span>
                      <span className="font-code text-[11px] text-muted">
                        {strings.severity[issue.severity]} · {strings.result.weightLabel} {issue.weight}
                      </span>
                    </div>
                    <h3 className="mt-2 text-sm font-bold text-fg">{issue.title}</h3>
                  </div>
                  <div className="shrink-0 font-code text-sm font-bold text-accent">
                    {issue.earned_points} / {issue.weight}
                  </div>
                </div>

                <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 font-code text-[11px] text-muted">
                  <span>
                    {strings.result.acceptedCategories}:{" "}
                    <strong className="text-fg">
                      {issue.accepted_categories.map((c) => labelById.get(c) ?? c).join(", ")}
                    </strong>
                  </span>
                  {issue.chosen_category && (
                    <span>
                      {strings.result.chosenCategory}:{" "}
                      <strong className="text-fg">
                        {labelById.get(issue.chosen_category) ?? issue.chosen_category}
                      </strong>
                    </span>
                  )}
                  <button
                    type="button"
                    onClick={() => jumpTo(targetRef)}
                    className="text-accent hover:underline"
                  >
                    {targetRef.file}:{targetRef.line} ({strings.result.openDiffLine})
                  </button>
                </div>

                <div className="mt-3 space-y-2 border-t border-line pt-3 text-sm">
                  <p className="text-fg">{issue.explanation}</p>
                  <p className="text-muted">
                    <strong className="font-code text-xs text-danger">{strings.result.whatHappens}:</strong>{" "}
                    {issue.production_impact}
                  </p>
                  <p className="text-muted">
                    <strong className="font-code text-xs text-ok">{strings.result.howToFix}:</strong>{" "}
                    {issue.fix}
                  </p>
                </div>
              </article>
            );
          })}
        </div>
      </section>

      {extraComments.length > 0 && (
        <section className="space-y-3">
          <h2 className="text-base font-bold text-fg">{strings.result.extraCommentsTitle}</h2>
          <div className="divide-y divide-line rounded-token border border-line bg-surface">
            {extraComments.map((item) => {
              const ref: LineRef = { file: item.file, side: item.side, line: item.line };
              return (
                <div key={lineKey(item.file, item.side, item.line)} className="p-4 text-sm">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2 font-code text-xs">
                      <span
                        className={
                          item.outcome === "false_positive" || item.outcome === "duplicate_wrong_penalty"
                            ? "font-bold text-danger"
                            : "font-bold text-muted"
                        }
                      >
                        {strings.result.outcomeLabel[item.outcome]}
                      </span>
                      <button
                        type="button"
                        onClick={() => jumpTo(ref)}
                        className="text-accent hover:underline"
                      >
                        {item.file}:{item.line}
                      </button>
                    </div>
                    <span className="font-code text-xs text-fg">{item.points_delta} pts</span>
                  </div>
                  <p className="mt-1 text-muted">{item.explanation}</p>
                  {item.note && (
                    <p className="mt-1 text-xs text-fg">
                      <span className="font-code text-muted">{strings.result.yourNote}:</span> {item.note}
                    </p>
                  )}
                </div>
              );
            })}
          </div>
        </section>
      )}

      <section id="annotated-diff" className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-base font-bold text-fg">{strings.result.annotatedDiffTitle}</h2>
          <div className="flex flex-wrap gap-1.5">
            {files.map((file) => (
              <button
                key={file.path}
                type="button"
                onClick={() => setSelectedFile(file.path)}
                className={`tap rounded-token border px-2.5 py-1 font-code text-xs ${
                  activeFile?.path === file.path
                    ? "border-accent bg-accent-soft text-fg"
                    : "border-line bg-surface text-muted hover:border-accent"
                }`}
              >
                {file.path}
              </button>
            ))}
          </div>
        </div>
        {activeFile && (
          <DiffViewer
            key={activeFile.path}
            file={activeFile}
            categories={categories}
            comments={result.comments}
            selectedLineKey={null}
            focusLineKey={focusLineKey}
            readOnly
            resultIssues={result.issues}
            resultComments={result.comments}
          />
        )}
      </section>
    </div>
  );
}

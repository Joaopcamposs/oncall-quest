// Sala de revisão: desktop em 3 colunas (arquivos, diff, marcações) e celular por abas com bottom sheet.
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  createSession,
  fetchCategories,
  fetchSession,
  submitReview,
} from "../api/client";
import { CommentSheet } from "../components/CommentSheet";
import { CommentsPanel } from "../components/CommentsPanel";
import { DeleteSessionButton } from "../components/DeleteSessionButton";
import { DiffViewer } from "../components/DiffViewer";
import { FileList } from "../components/FileList";
import { Markdown } from "../components/Markdown";
import { ResultView } from "../components/ResultView";
import { ScoringRulesModal } from "../components/ScoringRulesPanel";
import { lineKey } from "../lib/diff";
import {
  clearActiveSession,
  clearDraft,
  loadDraft,
  saveActiveSession,
  saveDraft,
  saveFirstResult,
} from "../lib/storage";
import type { DraftState, LineRef, ReviewCommentInput, Verdict } from "../types";
import { strings } from "../strings";

type MobileTab = "context" | "diff" | "comments";

/** Rota `/sessions/:sessionId`: remonta estado ao trocar de partida. */
export function ReviewPage() {
  const { sessionId = "" } = useParams();
  return <ReviewSessionView key={sessionId} sessionId={sessionId} />;
}

function ReviewSessionView({ sessionId }: { sessionId: string }) {
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const sessionQuery = useQuery({
    queryKey: ["session", sessionId],
    queryFn: () => fetchSession(sessionId),
    enabled: Boolean(sessionId),
  });

  const categoriesQuery = useQuery({
    queryKey: ["categories"],
    queryFn: fetchCategories,
    staleTime: Infinity,
  });

  const [draft, setDraft] = useState<DraftState>(() => loadDraft(sessionId));
  const [selectedFile, setSelectedFile] = useState<string>("");
  const [mobileTab, setMobileTab] = useState<MobileTab>("context");
  const [rulesOpen, setRulesOpen] = useState(false);
  const [contextOpenDesktop, setContextOpenDesktop] = useState(true);
  const [sheetLine, setSheetLine] = useState<{ ref: LineRef; content: string } | null>(null);
  const [focusLineKey, setFocusLineKey] = useState<string | null>(null);
  const [startingRetry, setStartingRetry] = useState(false);
  const lastTriggerRef = useRef<HTMLElement | null>(null);
  const deletedRef = useRef(false);

  const session = sessionQuery.data;

  useEffect(() => {
    if (!session || deletedRef.current) return;
    if (session.result) {
      clearActiveSession(session.session_id);
      clearDraft(session.session_id);
    } else {
      saveActiveSession({ sessionId: session.session_id, scenarioTitle: session.title });
    }
  }, [session]);

  const updateDraft = useCallback(
    (updater: (prev: DraftState) => DraftState) => {
      if (deletedRef.current) return;
      setDraft((prev) => {
        const next = updater(prev);
        if (!deletedRef.current) {
          saveDraft(sessionId, next);
        }
        return next;
      });
    },
    [sessionId],
  );

  const handleSessionDeleted = useCallback(() => {
    deletedRef.current = true;
    clearDraft(sessionId);
    clearActiveSession(sessionId);
    queryClient.removeQueries({ queryKey: ["session", sessionId] });
    navigate("/", { replace: true, state: { sessionDeleted: true } });
  }, [navigate, queryClient, sessionId]);

  const submitMutation = useMutation({
    mutationFn: (payload: DraftState) => submitReview(sessionId, payload),
    onSuccess: (result) => {
      clearDraft(sessionId);
      clearActiveSession(sessionId);
      if (session) {
        saveFirstResult(session.scenario_id, result.score, result.grade);
      }
      queryClient.setQueryData(["session", sessionId], (prev: typeof session) =>
        prev ? { ...prev, result, submitted_at: new Date().toISOString() } : prev,
      );
    },
  });

  const commentCounts = useMemo(() => {
    const map = new Map<string, number>();
    for (const comment of draft.comments) {
      map.set(comment.file, (map.get(comment.file) ?? 0) + 1);
    }
    return map;
  }, [draft.comments]);

  const existingForSheet = useMemo(() => {
    if (!sheetLine) return null;
    const key = lineKey(sheetLine.ref.file, sheetLine.ref.side, sheetLine.ref.line);
    return draft.comments.find((c) => lineKey(c.file, c.side, c.line) === key) ?? null;
  }, [sheetLine, draft.comments]);

  const closeSheet = useCallback(() => {
    setSheetLine(null);
    const trigger = lastTriggerRef.current;
    lastTriggerRef.current = null;
    window.setTimeout(() => trigger?.focus(), 0);
  }, []);

  const handleSaveComment = (comment: ReviewCommentInput) => {
    const key = lineKey(comment.file, comment.side, comment.line);
    updateDraft((prev) => {
      const idx = prev.comments.findIndex((c) => lineKey(c.file, c.side, c.line) === key);
      const nextComments =
        idx >= 0
          ? prev.comments.map((c, i) => (i === idx ? comment : c))
          : [...prev.comments, comment];
      return { ...prev, comments: nextComments };
    });
    closeSheet();
  };

  const handleDeleteComment = (ref: LineRef) => {
    const key = lineKey(ref.file, ref.side, ref.line);
    updateDraft((prev) => ({
      ...prev,
      comments: prev.comments.filter((c) => lineKey(c.file, c.side, c.line) !== key),
    }));
    if (sheetLine && lineKey(sheetLine.ref.file, sheetLine.ref.side, sheetLine.ref.line) === key) {
      closeSheet();
    }
  };

  const handleJumpToLine = (ref: LineRef) => {
    setSelectedFile(ref.file);
    setMobileTab("diff");
    setFocusLineKey(lineKey(ref.file, ref.side, ref.line));
  };

  const handleRetryScenario = async () => {
    if (!session) return;
    setStartingRetry(true);
    try {
      const { session_id } = await createSession(session.scenario_id);
      saveActiveSession({ sessionId: session_id, scenarioTitle: session.title });
      setSelectedFile("");
      navigate(`/sessions/${session_id}`);
    } finally {
      setStartingRetry(false);
    }
  };

  if (sessionQuery.isLoading || categoriesQuery.isLoading) {
    return <p className="p-8 font-code text-sm text-muted">{strings.loadingSession}</p>;
  }

  if (sessionQuery.isError || categoriesQuery.isError || !session || !categoriesQuery.data) {
    return (
      <div className="mx-auto max-w-lg space-y-4 p-8">
        <p role="alert" className="text-sm text-danger">
          {strings.errorGeneric}
        </p>
        <Link
          to="/"
          className="tap inline-flex items-center rounded-token border border-line bg-surface px-4 py-2 font-code text-xs hover:border-accent"
        >
          ← {strings.backToList}
        </Link>
      </div>
    );
  }

  const { categories, scoring_rules: rules } = categoriesQuery.data;

  if (session.result) {
    return (
      <ResultView
        result={session.result}
        files={session.files}
        categories={categories}
        startingRetry={startingRetry}
        onRetry={handleRetryScenario}
        deleteControl={
          <DeleteSessionButton sessionId={sessionId} onDeleted={handleSessionDeleted} />
        }
      />
    );
  }

  const activeFile = session.files.find((f) => f.path === selectedFile) ?? session.files[0];
  const selectedKey = sheetLine
    ? lineKey(sheetLine.ref.file, sheetLine.ref.side, sheetLine.ref.line)
    : null;

  return (
    <div className="mx-auto max-w-[120rem] pb-16 landscape:pb-4 lg:pb-6">
      {/* Cabeçalho compacto do PR */}
      <div className="border-b border-line bg-surface px-3 py-3 sm:px-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2 font-code text-[11px] text-muted">
              <Link to="/" className="text-accent hover:underline">
                ← PRs
              </Link>
              <span>PR #{session.pr.number}</span>
              <span>{session.pr.author}</span>
              <span className="hidden truncate sm:inline">
                {session.pr.source_branch} → {session.pr.target_branch}
              </span>
            </div>
            <h1 className="mt-1 truncate text-base font-bold text-fg sm:text-lg">{session.title}</h1>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <div className="hidden items-center gap-2 lg:flex">
              <button
                type="button"
                onClick={() => setContextOpenDesktop((prev) => !prev)}
                className="rounded-token border border-line bg-surface-2 px-3 py-1.5 font-code text-xs hover:border-accent"
              >
                {contextOpenDesktop ? "Ocultar contexto" : "Mostrar contexto"}
              </button>
              <button
                type="button"
                onClick={() => setRulesOpen(true)}
                className="rounded-token border border-line bg-surface-2 px-3 py-1.5 font-code text-xs hover:border-accent"
              >
                {strings.rulesToggle}
              </button>
            </div>
            <DeleteSessionButton sessionId={sessionId} onDeleted={handleSessionDeleted} />
          </div>
        </div>
      </div>

      {/* Navegação por abas no celular */}
      <div
        role="tablist"
        aria-label="Seções da revisão"
        className="sticky top-0 z-20 grid grid-cols-3 border-b border-line bg-surface lg:hidden"
      >
        {(
          [
            ["context", strings.tabs.context],
            ["diff", strings.tabs.diff],
            ["comments", `${strings.tabs.comments} (${draft.comments.length})`],
          ] as const
        ).map(([id, label]) => (
          <button
            key={id}
            role="tab"
            type="button"
            aria-selected={mobileTab === id}
            onClick={() => setMobileTab(id)}
            className={`tap border-b-2 px-2 py-2 font-code text-xs font-medium ${
              mobileTab === id
                ? "border-accent text-accent"
                : "border-transparent text-muted"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {/* Contexto expansível no desktop */}
      {contextOpenDesktop && (
        <div className="hidden border-b border-line bg-surface px-4 py-4 lg:grid lg:grid-cols-2 lg:gap-6">
          <div>
            <h2 className="mb-2 font-code text-xs font-bold uppercase tracking-wide text-accent">
              {strings.prDescriptionTitle}
            </h2>
            <Markdown>{session.description}</Markdown>
          </div>
          <div>
            <h2 className="mb-2 font-code text-xs font-bold uppercase tracking-wide text-accent">
              {strings.prContextTitle}
            </h2>
            <Markdown>{session.context}</Markdown>
          </div>
        </div>
      )}

      {/* Aba de contexto no celular */}
      {mobileTab === "context" && (
        <div className="space-y-5 p-3 lg:hidden">
          <section className="space-y-2 rounded-token border border-line bg-surface p-4">
            <h2 className="font-code text-xs font-bold uppercase tracking-wide text-accent">
              {strings.prDescriptionTitle}
            </h2>
            <Markdown>{session.description}</Markdown>
          </section>
          <section className="space-y-2 rounded-token border border-line bg-surface p-4">
            <h2 className="font-code text-xs font-bold uppercase tracking-wide text-accent">
              {strings.prContextTitle}
            </h2>
            <Markdown>{session.context}</Markdown>
          </section>
          <button
            type="button"
            onClick={() => setRulesOpen(true)}
            className="tap w-full rounded-token border border-line bg-surface-2 px-4 py-2 font-code text-xs hover:border-accent"
          >
            {strings.rulesToggle}
          </button>
        </div>
      )}

      {/* Workspace desktop (3 colunas) e celular (aba diff) */}
      <div
        className={`gap-4 p-3 sm:p-4 lg:grid lg:grid-cols-[15rem_minmax(0,1fr)_20rem] ${
          mobileTab === "diff" ? "block" : "hidden lg:grid"
        }`}
      >
        {/* Arquivos: sidebar no desktop */}
        <aside className="hidden lg:block">
          <div className="sticky top-[calc(var(--header-h)+1rem)]">
            <FileList
              files={session.files}
              selectedPath={activeFile?.path ?? ""}
              commentCounts={commentCounts}
              onSelect={(path) => {
                setSelectedFile(path);
                setFocusLineKey(null);
              }}
            />
          </div>
        </aside>

        {/* Seletor rápido de arquivos no celular */}
        <div className="mb-3 lg:hidden">
          <label htmlFor="mobile-file-select" className="sr-only">
            {strings.filePickerLabel}
          </label>
          <select
            id="mobile-file-select"
            value={activeFile?.path ?? ""}
            onChange={(event) => {
              setSelectedFile(event.target.value);
              setFocusLineKey(null);
            }}
            className="tap w-full rounded-token border border-line bg-surface px-3 py-2 font-code text-xs text-fg"
          >
            <optgroup label={strings.changedFilesTitle}>
              {session.files
                .filter((file) => file.status !== "unchanged")
                .map((file) => {
                  const count = commentCounts.get(file.path) ?? 0;
                  return (
                    <option key={file.path} value={file.path}>
                      {file.path} (+{file.additions} -{file.deletions})
                      {count > 0 ? ` · ${count} marc.` : ""}
                    </option>
                  );
                })}
            </optgroup>
            {session.files.some((file) => file.status === "unchanged") && (
              <optgroup label={strings.referenceFilesTitle}>
                {session.files
                  .filter((file) => file.status === "unchanged")
                  .map((file) => (
                    <option key={file.path} value={file.path}>
                      {file.path} ({strings.unchangedBadge})
                    </option>
                  ))}
              </optgroup>
            )}
          </select>
        </div>

        {/* Diff / Arquivo inteiro */}
        <div className="min-w-0 space-y-2">
          {activeFile && activeFile.status !== "unchanged" && (
            <p className="text-xs text-muted">{strings.addCommentHint}</p>
          )}
          {activeFile && (
            <DiffViewer
              key={activeFile.path}
              file={activeFile}
              categories={categories}
              comments={draft.comments}
              selectedLineKey={selectedKey}
              focusLineKey={focusLineKey}
              onSelectLine={(ref, content, trigger) => {
                lastTriggerRef.current = trigger;
                setSheetLine({ ref, content });
              }}
            />
          )}
        </div>

        {/* Lista de marcações e envio no desktop */}
        <div className="hidden lg:block">
          <div className="sticky top-[calc(var(--header-h)+1rem)]">
            <CommentsPanel
              categories={categories}
              comments={draft.comments}
              verdict={draft.verdict}
              maxComments={rules.max_comments}
              submitting={submitMutation.isPending}
              submitError={submitMutation.error instanceof Error ? submitMutation.error.message : null}
              onVerdictChange={(verdict: Verdict) => updateDraft((prev) => ({ ...prev, verdict }))}
              onJumpToLine={handleJumpToLine}
              onEditComment={(comment) => {
                const file = session.files.find((f) => f.path === comment.file);
                const lines = file?.hunks.flatMap((h) => h.lines) ?? [];
                const match = lines.find(
                  (l) =>
                    (comment.side === "old" && l.kind === "removed" && l.old_line === comment.line) ||
                    (comment.side === "new" && l.kind !== "removed" && l.new_line === comment.line),
                );
                setSelectedFile(comment.file);
                setSheetLine({
                  ref: { file: comment.file, side: comment.side, line: comment.line },
                  content: match?.content ?? "",
                });
              }}
              onRemoveComment={handleDeleteComment}
              onSubmit={() => submitMutation.mutate(draft)}
              onOpenRules={() => setRulesOpen(true)}
            />
          </div>
        </div>
      </div>

      {/* Aba de marcações no celular */}
      {mobileTab === "comments" && (
        <div className="p-3 lg:hidden">
          <CommentsPanel
            categories={categories}
            comments={draft.comments}
            verdict={draft.verdict}
            maxComments={rules.max_comments}
            submitting={submitMutation.isPending}
            submitError={submitMutation.error instanceof Error ? submitMutation.error.message : null}
            onVerdictChange={(verdict: Verdict) => updateDraft((prev) => ({ ...prev, verdict }))}
            onJumpToLine={handleJumpToLine}
            onEditComment={(comment) => {
              const file = session.files.find((f) => f.path === comment.file);
              const lines = file?.hunks.flatMap((h) => h.lines) ?? [];
              const match = lines.find(
                (l) =>
                  (comment.side === "old" && l.kind === "removed" && l.old_line === comment.line) ||
                  (comment.side === "new" && l.kind !== "removed" && l.new_line === comment.line),
              );
              setSelectedFile(comment.file);
              setMobileTab("diff");
              setSheetLine({
                ref: { file: comment.file, side: comment.side, line: comment.line },
                content: match?.content ?? "",
              });
            }}
            onRemoveComment={handleDeleteComment}
            onSubmit={() => submitMutation.mutate(draft)}
            onOpenRules={() => setRulesOpen(true)}
          />
        </div>
      )}

      {/* Barra fixa inferior apenas em retrato no celular; em paisagem preserva área vertical */}
      {mobileTab === "diff" && (
        <div className="fixed inset-x-0 bottom-0 z-20 flex items-center justify-between gap-2 border-t border-line bg-surface px-3 py-2 landscape:hidden lg:hidden">
          <button
            type="button"
            onClick={() => setMobileTab("context")}
            className="tap rounded-token border border-line bg-surface-2 px-3 py-1.5 font-code text-xs"
          >
            {strings.tabs.context}
          </button>
          <button
            type="button"
            onClick={() => setMobileTab("comments")}
            className="tap flex-1 rounded-token bg-accent px-3 py-1.5 font-code text-xs font-bold text-on-accent"
          >
            {strings.tabs.comments} ({draft.comments.length}/{rules.max_comments}) ·{" "}
            {strings.commentsPanel.submitCta}
          </button>
        </div>
      )}

      <CommentSheet
        key={selectedKey ?? "closed"}
        open={sheetLine !== null}
        lineRef={sheetLine?.ref ?? null}
        lineContent={sheetLine?.content ?? ""}
        existing={existingForSheet}
        categories={categories}
        limitReached={draft.comments.length >= rules.max_comments}
        onSave={handleSaveComment}
        onDelete={handleDeleteComment}
        onClose={closeSheet}
      />
      <ScoringRulesModal open={rulesOpen} onClose={() => setRulesOpen(false)} />
    </div>
  );
}

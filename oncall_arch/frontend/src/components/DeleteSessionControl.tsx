// Controle de remoção de partida com confirmação na própria página e foco acessível.
import { useEffect, useRef, useState } from "react";
import { ApiError, deleteSession } from "../api/client";
import { strings } from "../strings";

interface DeleteSessionControlProps {
  sessionId: string;
  onBeforeDelete?: () => void;
  onDeleted: () => void;
}

/** Botão discreto que troca no lugar por confirmação inline antes de apagar a partida. */
export function DeleteSessionControl({
  sessionId,
  onBeforeDelete,
  onDeleted,
}: DeleteSessionControlProps) {
  const [confirming, setConfirming] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const triggerRef = useRef<HTMLButtonElement | null>(null);
  const cancelRef = useRef<HTMLButtonElement | null>(null);
  const shouldRestoreFocusRef = useRef(false);

  useEffect(() => {
    if (confirming) {
      cancelRef.current?.focus();
    } else if (shouldRestoreFocusRef.current) {
      shouldRestoreFocusRef.current = false;
      triggerRef.current?.focus();
    }
  }, [confirming]);

  useEffect(() => {
    if (!confirming || deleting) return;
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        event.preventDefault();
        shouldRestoreFocusRef.current = true;
        setError(null);
        setConfirming(false);
      }
    }
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [confirming, deleting]);

  function handleOpen() {
    setError(null);
    setConfirming(true);
  }

  function handleCancel() {
    if (deleting) return;
    shouldRestoreFocusRef.current = true;
    setError(null);
    setConfirming(false);
  }

  async function handleConfirm() {
    if (deleting) return;
    setDeleting(true);
    setError(null);
    onBeforeDelete?.();
    try {
      await deleteSession(sessionId);
      onDeleted();
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) {
        onDeleted();
        return;
      }
      setError(err instanceof Error && err.message ? err.message : strings.deleteSessionError);
      setDeleting(false);
    }
  }

  return (
    <div className="flex flex-col items-start gap-2 border-t border-line pt-4">
      {!confirming ? (
        <button
          ref={triggerRef}
          type="button"
          onClick={handleOpen}
          className="tap cursor-pointer rounded-token border border-line bg-surface px-3 py-1.5 font-code text-xs text-muted hover:border-danger hover:text-danger"
        >
          {strings.deleteSessionButton}
        </button>
      ) : (
        <div
          role="group"
          aria-label={strings.deleteSessionButton}
          className="flex w-full max-w-full flex-col gap-2 rounded-token border border-danger bg-danger-soft p-3 sm:w-auto sm:flex-row sm:flex-wrap sm:items-center"
        >
          <p className="text-xs font-medium text-fg sm:mr-2">
            {strings.deleteSessionConfirmPrompt}
          </p>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={deleting}
              onClick={() => void handleConfirm()}
              className="tap cursor-pointer rounded-token border border-danger bg-danger px-3 py-1.5 font-code text-xs font-bold text-on-accent disabled:cursor-not-allowed disabled:opacity-60"
            >
              {deleting ? strings.deleteSessionDeleting : strings.deleteSessionConfirmAction}
            </button>
            <button
              ref={cancelRef}
              type="button"
              disabled={deleting}
              onClick={handleCancel}
              className="tap cursor-pointer rounded-token border border-line bg-surface px-3 py-1.5 font-code text-xs text-fg hover:border-accent disabled:cursor-not-allowed disabled:opacity-60"
            >
              {strings.deleteSessionCancel}
            </button>
          </div>
        </div>
      )}

      {error && (
        <p role="alert" className="font-code text-xs text-danger">
          {error}
        </p>
      )}
    </div>
  );
}

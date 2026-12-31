// Botão para apagar a partida com confirmação no próprio lugar e foco acessível.
import { useEffect, useRef, useState } from "react";
import { ApiError, deleteSession } from "../api/client";
import { strings } from "../strings";

interface Props {
  sessionId: string;
  onDeleted: () => void;
}

/** Exige confirmação inline antes de chamar DELETE; trata 204 e 404 como já apagada. */
export function DeleteSessionButton({ sessionId, onDeleted }: Props) {
  const [confirming, setConfirming] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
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

  const handleCancel = () => {
    if (deleting) return;
    shouldRestoreFocusRef.current = true;
    setErrorMessage(null);
    setConfirming(false);
  };

  const handleConfirm = async () => {
    setDeleting(true);
    setErrorMessage(null);
    try {
      await deleteSession(sessionId);
      onDeleted();
    } catch (error) {
      if (error instanceof ApiError && error.status === 404) {
        onDeleted();
        return;
      }
      setErrorMessage(error instanceof Error ? error.message : strings.errorGeneric);
      setDeleting(false);
    }
  };

  if (!confirming) {
    return (
      <div className="flex flex-wrap items-center gap-2">
        <button
          ref={triggerRef}
          type="button"
          onClick={() => {
            setErrorMessage(null);
            setConfirming(true);
          }}
          className="tap rounded-token border border-line bg-surface-2 px-3 py-1.5 font-code text-xs text-muted hover:border-danger hover:text-danger"
        >
          {strings.deleteSession.trigger}
        </button>
      </div>
    );
  }

  return (
    <div
      className="flex max-w-full flex-wrap items-center gap-2 rounded-token border border-danger bg-danger-soft px-3 py-2"
      onKeyDown={(event) => {
        if (event.key === "Escape") {
          event.stopPropagation();
          handleCancel();
        }
      }}
    >
      <span className="text-xs font-medium text-fg">{strings.deleteSession.confirmText}</span>
      <button
        type="button"
        disabled={deleting}
        onClick={handleConfirm}
        className="tap rounded-token bg-surface px-3 py-1.5 font-code text-xs font-bold text-danger border border-danger hover:opacity-90 disabled:opacity-60"
      >
        {deleting ? strings.deleteSession.deleting : strings.deleteSession.confirmAction}
      </button>
      <button
        ref={cancelRef}
        type="button"
        disabled={deleting}
        onClick={handleCancel}
        className="tap rounded-token border border-line bg-surface px-3 py-1.5 font-code text-xs text-fg hover:border-accent disabled:opacity-60"
      >
        {strings.deleteSession.cancel}
      </button>
      {errorMessage && (
        <span role="alert" className="w-full text-xs text-danger">
          {errorMessage}
        </span>
      )}
    </div>
  );
}

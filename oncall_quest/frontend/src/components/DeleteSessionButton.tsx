// Botão com confirmação no lugar para apagar uma partida no servidor e limpar o estado local.
import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api, isSessionGone } from "../api/client";
import { forgetSession } from "../lib/storage";

/** Mensagem exibida depois que a partida é apagada (204 ou 404). */
export const DELETED_NOTICE = "Partida apagada.";

const SESSION_QUERY_PREFIXES = new Set([
  "session",
  "recording",
  "summary",
  "round",
  "turn",
  "llm-key",
]);

function isSessionQuery(queryKey: readonly unknown[], sessionId: string): boolean {
  return (
    typeof queryKey[0] === "string"
    && SESSION_QUERY_PREFIXES.has(queryKey[0])
    && queryKey[1] === sessionId
  );
}

interface Props {
  sessionId: string;
  /** Texto visível no botão antes da confirmação. */
  label?: string;
  /** Nome acessível completo (útil na lista para identificar qual partida). */
  ariaLabel?: string;
  /** Chamado depois de limpar o armazenamento local e antes de limpar o cache da partida. */
  onDeleted: () => void;
}

/** Botão que pede confirmação no lugar antes de chamar `DELETE /api/sessions/{sid}`. */
export function DeleteSessionButton({
  sessionId,
  label = "Apagar esta partida",
  ariaLabel,
  onDeleted,
}: Props) {
  const queryClient = useQueryClient();
  const [confirming, setConfirming] = useState(false);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const cancelRef = useRef<HTMLButtonElement>(null);
  const restoreFocusRef = useRef(false);

  const remove = useMutation({
    mutationFn: async () => {
      try {
        await api.deleteSession(sessionId);
      } catch (err) {
        // 404 indica que a partida já não existe no servidor; tratamos como apagada.
        if (isSessionGone(err)) return;
        throw err;
      }
    },
    onSuccess: () => {
      forgetSession(sessionId);
      onDeleted();
      const predicate = (q: { queryKey: readonly unknown[] }) => isSessionQuery(q.queryKey, sessionId);
      void queryClient.cancelQueries({ predicate });
      queryClient.removeQueries({ predicate });
    },
  });

  useEffect(() => {
    if (confirming) {
      cancelRef.current?.focus();
    } else if (restoreFocusRef.current) {
      restoreFocusRef.current = false;
      triggerRef.current?.focus();
    }
  }, [confirming]);

  function handleCancel() {
    if (remove.isPending) return;
    restoreFocusRef.current = true;
    remove.reset();
    setConfirming(false);
  }

  function handleKeyDown(e: KeyboardEvent<HTMLDivElement>) {
    if (e.key === "Escape") {
      e.preventDefault();
      handleCancel();
    }
  }

  if (!confirming) {
    return (
      <button
        ref={triggerRef}
        type="button"
        aria-label={ariaLabel}
        onClick={() => {
          remove.reset();
          setConfirming(true);
        }}
        className="tap rounded-token border border-danger bg-surface px-4 py-2 font-code text-sm font-bold text-danger transition hover:bg-danger-soft disabled:cursor-not-allowed disabled:opacity-50"
      >
        {label}
      </button>
    );
  }

  const errorMessage = remove.error instanceof Error
    ? remove.error.message
    : "Não foi possível apagar a partida.";

  return (
    <div
      onKeyDown={handleKeyDown}
      className="flex min-w-0 max-w-full flex-col gap-2 rounded-token border border-danger bg-danger-soft p-3"
    >
      <p className="text-sm text-fg">Apagar esta partida? Não dá para desfazer.</p>
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          disabled={remove.isPending}
          onClick={() => remove.mutate()}
          className="tap rounded-token border border-danger bg-surface px-4 py-2 font-code text-sm font-bold text-danger transition hover:bg-danger-soft disabled:cursor-not-allowed disabled:opacity-50"
        >
          {remove.isPending ? "Apagando…" : "Apagar de vez"}
        </button>
        <button
          ref={cancelRef}
          type="button"
          disabled={remove.isPending}
          onClick={handleCancel}
          className="tap rounded-token border border-line bg-surface px-4 py-2 font-code text-sm font-bold transition hover:bg-surface-2 disabled:cursor-not-allowed disabled:opacity-50"
        >
          Cancelar
        </button>
      </div>
      {remove.isError && (
        <p role="alert" className="text-xs font-semibold text-danger">
          {errorMessage}
        </p>
      )}
    </div>
  );
}

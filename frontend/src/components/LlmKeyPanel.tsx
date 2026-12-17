// Painel opcional da chave do Gemini do jogador: envia, mascara, exibe prazo e esquece sem persistir no navegador.
import { useId, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "../api/client";
import type { LlmKeyStatus } from "../types";
import { Button } from "./Feedback";

interface Props {
  sessionId: string;
}

/** Formata o prazo ISO-8601 em hora local legível. */
function formatLocalExpiry(iso: string | null): string | null {
  if (!iso) return null;
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return null;
  return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

/** Painel da chave do Gemini para a sessão atual; oculto quando o servidor desliga o LLM. */
export function LlmKeyPanel({ sessionId }: Props) {
  const inputId = useId();
  const qc = useQueryClient();
  const [apiKey, setApiKey] = useState("");

  const configQuery = useQuery({
    queryKey: ["config"],
    queryFn: api.getConfig,
  });

  const llmAvailable = configQuery.data?.llm_available === true;
  const defaultJudge = configQuery.data?.default_judge === true;

  const keyQuery = useQuery({
    queryKey: ["llm-key", sessionId],
    queryFn: () => api.getLlmKeyStatus(sessionId),
    enabled: llmAvailable,
  });

  const saveKey = useMutation({
    mutationFn: (key: string) => api.setLlmKey(sessionId, key),
    onSuccess: (status: LlmKeyStatus) => {
      qc.setQueryData(["llm-key", sessionId], status);
      // Limpa state.variables da mutation para não reter a chave em memória após o envio.
      saveKey.reset();
    },
  });

  const forgetKey = useMutation({
    mutationFn: () => api.deleteLlmKey(sessionId),
    onSuccess: () => {
      qc.setQueryData<LlmKeyStatus>(["llm-key", sessionId], {
        enabled: false,
        masked: null,
        expires_at: null,
      });
      void qc.invalidateQueries({ queryKey: ["llm-key", sessionId] });
    },
  });

  if (!llmAvailable && !defaultJudge) {
    return null;
  }

  if (!llmAvailable && defaultJudge) {
    return (
      <section aria-label="Privacidade do juiz LLM" className="rounded-token border border-line bg-surface p-3 text-xs text-muted">
        Suas respostas são enviadas ao Google Gemini para a correção da nota.
      </section>
    );
  }

  const status = keyQuery.data;
  const expiryLabel = formatLocalExpiry(status?.expires_at ?? null);

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    const trimmed = apiKey.trim();
    if (!trimmed) return;
    // Limpa o campo imediatamente ao enviar para não manter a chave em memória na UI.
    setApiKey("");
    saveKey.mutate(trimmed);
  }

  const saveErrorMessage =
    saveKey.error instanceof ApiError && saveKey.error.status === 422
      ? "Chave do Gemini inválida."
      : saveKey.error instanceof Error
        ? saveKey.error.message
        : null;

  return (
    <section aria-label="Integração com LLM" className="rounded-token border border-line bg-surface p-3 text-sm">
      {status?.enabled ? (
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="space-y-0.5">
            <p className="font-code text-xs text-fg">
              Gemini ativo: <span className="text-accent">{status.masked}</span>
              {expiryLabel ? <span className="text-muted"> · expira às {expiryLabel}</span> : null}
            </p>
            <p className="text-xs text-muted">
              A chave é usada só para corrigir a nota ao fim de cada etapa. No plano gratuito do Gemini, o Google pode usar o que for enviado para melhorar os produtos dele, com revisão humana; não escreva dados pessoais ou da empresa.
            </p>
          </div>
          <Button
            type="button"
            variant="ghost"
            disabled={forgetKey.isPending}
            onClick={() => forgetKey.mutate()}
          >
            Esquecer chave
          </Button>
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="space-y-2">
          <div className="flex flex-wrap items-end gap-2">
            <div className="min-w-[14rem] flex-1">
              <label htmlFor={inputId} className="block font-code text-xs font-bold text-muted">
                Chave do Gemini (opcional)
              </label>
              <input
                id={inputId}
                type="password"
                autoComplete="off"
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                placeholder="Cole sua chave AIza…"
                className="mt-1 w-full rounded-token border border-line bg-surface-2 px-3 py-1.5 font-code text-sm text-fg"
              />
            </div>
            <Button type="submit" disabled={saveKey.isPending || apiKey.trim().length === 0}>
              {saveKey.isPending ? "Validando…" : "Usar minha chave"}
            </Button>
          </div>
          <p className="text-xs text-muted">
            A chave é usada só para corrigir a nota ao fim de cada etapa. No plano gratuito do Gemini, o Google pode usar o que for enviado para melhorar os produtos dele, com revisão humana; não escreva dados pessoais ou da empresa.
          </p>
          {defaultJudge && (
            <p className="text-xs text-muted">
              Suas respostas são enviadas ao Google Gemini para a correção da nota.
            </p>
          )}
          {saveErrorMessage && (
            <p role="alert" className="rounded-token border border-danger bg-danger-soft px-2.5 py-1.5 text-xs text-danger">
              {saveErrorMessage}
            </p>
          )}
        </form>
      )}
    </section>
  );
}

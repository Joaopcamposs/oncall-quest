// Registro das aberturas de artefato no servidor (vale ponto de evidência), com confirmação, nova tentativa e espera no envio.
import { useCallback, useRef, useState } from "react";
import { api, isSessionGone } from "../api/client";
import { loadOpened, saveOpened } from "./storage";

const RETRY_DELAYS_MS = [300, 900];
const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

/**
 * Controla as aberturas de uma sessão. Um artefato só conta como aberto quando o servidor confirma (204);
 * falhas são repetidas e `flush` espera as pendentes antes de enviar as respostas.
 */
export function useArtifactOpens(sessionId: string) {
  const [opened, setOpened] = useState(() => loadOpened(sessionId));
  const confirmed = useRef(opened);
  const viewed = useRef(new Set<string>());
  const pending = useRef(new Map<string, Promise<void>>());

  const register = useCallback(
    (id: string): Promise<void> => {
      if (confirmed.current.has(id)) return Promise.resolve();
      const running = pending.current.get(id);
      if (running) return running;
      const attempt = async () => {
        for (let n = 0; ; n++) {
          try {
            await api.openArtifact(sessionId, id);
            const next = new Set(confirmed.current).add(id);
            confirmed.current = next;
            saveOpened(sessionId, next);
            setOpened(next);
            return;
          } catch (error) {
            if (isSessionGone(error) || n >= RETRY_DELAYS_MS.length) throw error;
            await sleep(RETRY_DELAYS_MS[n]!);
          }
        }
      };
      const promise = attempt().finally(() => pending.current.delete(id));
      pending.current.set(id, promise);
      return promise;
    },
    [sessionId],
  );

  /** Chamado ao abrir um artefato: registra no servidor sem bloquear a UI. */
  const open = useCallback(
    (id: string) => {
      viewed.current.add(id);
      register(id).catch(() => {}); // o envio das respostas tenta de novo e avisa
    },
    [register],
  );

  /** Espera (e repete) as aberturas ainda não confirmadas; falha se alguma não for registrada. */
  const flush = useCallback(async () => {
    const ids = [...viewed.current].filter((id) => !confirmed.current.has(id));
    const results = await Promise.allSettled(ids.map(register));
    const failed = results.find((r) => r.status === "rejected");
    if (!failed) return;
    if (isSessionGone(failed.reason)) throw failed.reason;
    throw new Error("Não consegui registrar os artefatos que você abriu. Verifique a conexão e envie de novo.");
  }, [register]);

  return { opened, open, flush };
}

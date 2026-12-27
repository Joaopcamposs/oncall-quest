// Lista cronológica de mensagens da rodada em turnos, com rolagem automática para o fim.
import { useEffect, useRef } from "react";
import type { Character, TranscriptEntry } from "../types";
import { Markdown } from "./Markdown";

/** Entrada exibida na transcrição; mensagens locais (ex.: cobrança do cronômetro) não vêm do servidor. */
export interface DisplayTranscriptEntry extends TranscriptEntry {
  local?: boolean;
}

interface Props {
  entries: DisplayTranscriptEntry[];
  characters?: Character[];
  playerName?: string | null;
  autoScroll?: boolean;
}

function formatSender(from: string, characters?: Character[], playerName?: string | null): string {
  if (from === "player") return playerName?.trim() || "Você";
  if (from === "pagerduty") return "PagerDuty";
  const match = characters?.find((c) => c.id === from);
  if (match) return match.name;
  return from.charAt(0).toUpperCase() + from.slice(1);
}

/** Transcrição em ordem cronológica; mantém o fim visível quando chegam novas entradas. */
export function Transcript({ entries, characters, playerName, autoScroll = true }: Props) {
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!autoScroll) return;
    bottomRef.current?.scrollIntoView?.({ block: "end" });
  }, [entries.length, autoScroll]);

  const playerLabel = playerName?.trim() || "Você";

  return (
    <section aria-label="Conversa do plantão" className="space-y-2.5">
      <ol className="space-y-2.5">
        {entries.map((entry, idx) => {
          const key = entry.local ? `local-${idx}-${entry.seq}` : `srv-${entry.seq}`;
          if (entry.kind === "action") {
            return (
              <li key={key} className="border-l-2 border-accent pl-3 py-1 font-code text-xs text-muted">
                {entry.text}
              </li>
            );
          }
          if (entry.kind === "player") {
            return (
              <li key={key} className="ml-4 rounded-token border border-line bg-surface-2 px-3.5 py-2.5 sm:ml-8">
                <p className="mb-1 break-words font-code text-xs font-bold text-fg">{playerLabel}</p>
                <div className="text-sm">
                  <Markdown>{entry.text}</Markdown>
                </div>
              </li>
            );
          }
          const isAlert = entry.from === "pagerduty";
          const sender = formatSender(entry.from, characters, playerName);
          return (
            <li
              key={key}
              className={
                isAlert
                  ? "rounded-token border border-danger bg-danger-soft px-3.5 py-2.5"
                  : "mr-4 rounded-token border border-line bg-surface px-3.5 py-2.5 sm:mr-8"
              }
            >
              <div className="mb-1 flex flex-wrap items-center gap-2">
                <p className={`font-code text-xs font-bold ${isAlert ? "text-danger" : "text-accent"}`}>
                  {isAlert ? `🔴 ${sender}` : sender}
                </p>
                {entry.local && (
                  <span
                    className="rounded-full border border-warn bg-warn-soft px-2 py-0.5 font-code text-[11px] font-medium text-warn"
                    title="Mensagem local do cronômetro (não salva no servidor)"
                  >
                    local
                  </span>
                )}
              </div>
              <div className="text-sm">
                <Markdown>{entry.text}</Markdown>
              </div>
            </li>
          );
        })}
      </ol>
      <div ref={bottomRef} />
    </section>
  );
}

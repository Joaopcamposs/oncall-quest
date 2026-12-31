// Comando de terminal com botão de copiar.
import { useState } from "react";
import { strings } from "../strings";

/** Um comando; a linha longa rola dentro da caixa, nunca a página. */
export function Command({ text }: { text: string }) {
  const [label, setLabel] = useState<string>(strings.copy);

  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setLabel(strings.copied);
    } catch {
      // Sem permissão ou fora de contexto seguro: a pessoa copia à mão.
      setLabel(strings.copyFailed);
    }
    window.setTimeout(() => setLabel(strings.copy), 2000);
  }

  return (
    <div className="bg-surface-2 rounded-token mt-2 flex items-start gap-2 p-2">
      <pre className="min-w-0 flex-1 overflow-x-auto py-2 pl-1 font-code text-sm" tabIndex={0}>
        <code>{text}</code>
      </pre>
      <button
        type="button"
        onClick={copy}
        aria-live="polite"
        className="tap shrink-0 rounded-token border border-line bg-surface px-3 py-1.5 font-code text-xs text-accent"
      >
        {label}
      </button>
    </div>
  );
}

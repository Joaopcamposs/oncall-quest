// Peças pequenas de feedback: carregando, erro, vazio e botão.
import type { ReactNode } from "react";

/** Indicador de carregamento acessível. */
export function Loading({ label = "Carregando…" }: { label?: string }) {
  return (
    <div role="status" className="flex items-center gap-3 p-8 text-muted justify-center">
      <span aria-hidden className="h-4 w-4 rounded-full border-2 border-accent border-t-transparent animate-spin" />
      {label}
    </div>
  );
}

/** Caixa de erro com botão opcional de tentar de novo. */
export function ErrorBox({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const msg = error instanceof Error ? error.message : "Algo deu errado.";
  return (
    <div role="alert" className="m-4 rounded-token border border-danger bg-danger-soft p-4">
      <p className="font-semibold text-danger">Erro</p>
      <p className="text-sm mt-1">{msg}</p>
      {onRetry && (
        <Button variant="ghost" className="mt-3" onClick={onRetry}>Tentar novamente</Button>
      )}
    </div>
  );
}

/** Estado vazio. */
export function Empty({ children }: { children: ReactNode }) {
  return <p className="p-6 text-center text-muted text-sm">{children}</p>;
}

/** Botão primário (âmbar) ou secundário (`ghost`). */
export function Button({ variant = "primary", className = "", ...props }: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "ghost" }) {
  const base = "tap rounded-token px-4 py-2 font-code font-bold text-sm transition disabled:opacity-50 disabled:cursor-not-allowed";
  const v = variant === "primary" ? "bg-accent text-on-accent hover:brightness-110" : "border border-line bg-surface hover:bg-surface-2";
  return <button className={`${base} ${v} ${className}`} {...props} />;
}

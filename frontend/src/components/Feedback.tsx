import type { ReactNode } from "react";

export function Loading({ label = "Carregando…" }: { label?: string }) {
  return (
    <div role="status" className="flex items-center gap-3 p-8 text-muted justify-center">
      <span aria-hidden className="h-4 w-4 rounded-full border-2 border-accent border-t-transparent animate-spin" />
      {label}
    </div>
  );
}

export function ErrorBox({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const msg = error instanceof Error ? error.message : "Algo deu errado.";
  return (
    <div role="alert" className="m-4 rounded-token border border-danger bg-danger-soft p-4">
      <p className="font-semibold text-danger">Erro</p>
      <p className="text-sm mt-1">{msg}</p>
      {onRetry && (
        <button onClick={onRetry} className="mt-3 rounded-token border border-line bg-surface px-3 py-1.5 text-sm hover:bg-surface-2">
          Tentar novamente
        </button>
      )}
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="p-6 text-center text-muted text-sm">{children}</p>;
}

export function Button({ variant = "primary", className = "", ...props }: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "ghost" }) {
  const base = "rounded-token px-4 py-2 font-semibold text-sm transition disabled:opacity-50 disabled:cursor-not-allowed";
  const v = variant === "primary" ? "bg-accent text-on-accent hover:brightness-110" : "border border-line bg-surface hover:bg-surface-2";
  return <button className={`${base} ${v} ${className}`} {...props} />;
}

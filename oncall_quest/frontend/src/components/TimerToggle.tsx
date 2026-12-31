// Interruptor no cabeçalho para ligar/desligar o cronômetro opcional (salvo em localStorage).
import { saveTimerEnabled } from "../lib/storage";
import { useTimerEnabled } from "../lib/timer";

/** Alterna o modo "Jogar com cronômetro" usando apenas tokens da marca. */
export function TimerToggle() {
  const enabled = useTimerEnabled();

  return (
    <button
      type="button"
      role="switch"
      aria-checked={enabled}
      aria-label="Jogar com cronômetro"
      title="Jogar com cronômetro"
      onClick={() => saveTimerEnabled(!enabled)}
      className={`tap inline-flex shrink-0 items-center gap-2 rounded-token border px-2.5 py-1.5 font-code text-xs transition sm:px-3 ${
        enabled
          ? "border-accent bg-accent-soft text-accent"
          : "border-line bg-surface-2 text-muted hover:border-accent hover:text-fg"
      }`}
    >
      <span aria-hidden="true">⏱</span>
      <span className="hidden md:inline">Jogar com cronômetro</span>
      <span
        aria-hidden="true"
        className={`h-2 w-2 rounded-full ${enabled ? "bg-accent" : "border border-line bg-surface"}`}
      />
    </button>
  );
}

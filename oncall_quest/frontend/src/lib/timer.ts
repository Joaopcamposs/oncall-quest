// Hook e utilitários do cronômetro opcional do frontend (não vai ao servidor).
import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { loadTimerEnabled, subscribeTimerEnabled } from "./storage";

/** Formata segundos restantes no padrão `⏱ m:ss`. */
export function formatTimer(seconds: number): string {
  const safe = Math.max(0, Math.floor(seconds));
  const mins = Math.floor(safe / 60);
  const secs = String(safe % 60).padStart(2, "0");
  return `⏱ ${mins}:${secs}`;
}

/** Lê e reage ao interruptor "Jogar com cronômetro" salvo no localStorage. */
export function useTimerEnabled(): boolean {
  return useSyncExternalStore(subscribeTimerEnabled, loadTimerEnabled, () => false);
}

/** Contagem regressiva por turno; cancela quando `cancel` é chamado ou quando `seconds` muda. */
export function useTurnTimer(
  seconds: number | null,
  onExpire: () => void,
): { remaining: number | null; cancel: () => void } {
  const [prevSeconds, setPrevSeconds] = useState(seconds);
  const [cancelled, setCancelled] = useState(false);
  const [remaining, setRemaining] = useState<number | null>(() =>
    seconds !== null && seconds > 0 ? seconds : null,
  );

  if (seconds !== prevSeconds) {
    setPrevSeconds(seconds);
    setCancelled(false);
    setRemaining(seconds !== null && seconds > 0 ? seconds : null);
  }

  const onExpireRef = useRef(onExpire);
  useEffect(() => {
    onExpireRef.current = onExpire;
  }, [onExpire]);

  useEffect(() => {
    if (seconds === null || seconds <= 0 || cancelled) return;
    let left = seconds;
    const id = window.setInterval(() => {
      left -= 1;
      if (left <= 0) {
        window.clearInterval(id);
        setRemaining(null);
        onExpireRef.current();
      } else {
        setRemaining(left);
      }
    }, 1000);
    return () => window.clearInterval(id);
  }, [seconds, cancelled]);

  const cancel = useCallback(() => {
    setCancelled(true);
    setRemaining(null);
  }, []);

  return { remaining, cancel };
}

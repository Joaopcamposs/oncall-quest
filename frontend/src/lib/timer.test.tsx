// Testes unitários do cronômetro (hook useTurnTimer, persistência e TimerToggle).
import { act, render, renderHook, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { TimerToggle } from "../components/TimerToggle";
import { loadTimerEnabled, saveTimerEnabled } from "./storage";
import { formatTimer, useTurnTimer } from "./timer";

describe("useTurnTimer", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it("counts down every second and calls onExpire when reaching zero", () => {
    vi.useFakeTimers();
    const onExpire = vi.fn();
    const { result } = renderHook(() => useTurnTimer(120, onExpire));

    expect(result.current.remaining).toBe(120);
    expect(formatTimer(result.current.remaining!)).toBe("⏱ 2:00");

    act(() => {
      vi.advanceTimersByTime(1000);
    });
    expect(result.current.remaining).toBe(119);
    expect(formatTimer(result.current.remaining!)).toBe("⏱ 1:59");
    expect(onExpire).not.toHaveBeenCalled();

    act(() => {
      vi.advanceTimersByTime(119_000);
    });
    expect(result.current.remaining).toBeNull();
    expect(onExpire).toHaveBeenCalledTimes(1);
  });

  it("cancel stops the countdown and prevents onExpire", () => {
    vi.useFakeTimers();
    const onExpire = vi.fn();
    const { result } = renderHook(() => useTurnTimer(60, onExpire));

    act(() => {
      vi.advanceTimersByTime(10_000);
    });
    expect(result.current.remaining).toBe(50);

    act(() => {
      result.current.cancel();
    });
    expect(result.current.remaining).toBeNull();

    act(() => {
      vi.advanceTimersByTime(60_000);
    });
    expect(onExpire).not.toHaveBeenCalled();
  });
});

describe("TimerToggle and storage", () => {
  it("toggle persists in localStorage", async () => {
    expect(loadTimerEnabled()).toBe(false);
    const first = render(<TimerToggle />);
    const toggle = screen.getByRole("switch", { name: /Jogar com cronômetro/i });
    expect(toggle).toHaveAttribute("aria-checked", "false");

    await userEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-checked", "true");
    expect(localStorage.getItem("oncall.timer")).toBe("true");
    expect(loadTimerEnabled()).toBe(true);
    first.unmount();

    const second = render(<TimerToggle />);
    expect(screen.getByRole("switch", { name: /Jogar com cronômetro/i })).toHaveAttribute("aria-checked", "true");
    second.unmount();

    saveTimerEnabled(false);
    expect(loadTimerEnabled()).toBe(false);
  });
});

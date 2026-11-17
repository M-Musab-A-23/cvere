import { act, renderHook } from "@testing-library/react";
import { PresenceContext } from "motion/react";
import { createElement, type ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { SCENE_FALLBACK_MS, useAfterIdle } from "./useSceneEnabled";

beforeEach(() => {
  vi.useFakeTimers();
  // Idle callbacks run at once here; the rule under test is what starts them.
  vi.stubGlobal("requestIdleCallback", (fn: () => void) => window.setTimeout(fn, 0));
  vi.stubGlobal("cancelIdleCallback", (id: number) => window.clearTimeout(id));
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("useAfterIdle", () => {
  it("waits for the visitor's first movement after the page has loaded", () => {
    const { result } = renderHook(() => useAfterIdle(true));
    expect(result.current).toBe(false);
    act(() => vi.advanceTimersByTime(1000));
    expect(result.current).toBe(false);
    act(() => {
      window.dispatchEvent(new Event("pointermove"));
      vi.advanceTimersByTime(10);
    });
    expect(result.current).toBe(true);
  });

  it("starts anyway after the fallback time with no movement", () => {
    const { result } = renderHook(() => useAfterIdle(true));
    act(() => vi.advanceTimersByTime(SCENE_FALLBACK_MS - 10));
    expect(result.current).toBe(false);
    act(() => vi.advanceTimersByTime(20));
    expect(result.current).toBe(true);
  });

  it("never starts when the scene is not wanted", () => {
    const { result } = renderHook(() => useAfterIdle(false));
    act(() => {
      window.dispatchEvent(new Event("pointermove"));
      vi.advanceTimersByTime(SCENE_FALLBACK_MS * 2);
    });
    expect(result.current).toBe(false);
  });

  it("never starts on a page that is leaving, even when the leaving click is the first movement", () => {
    // AnimatePresence marks a page that is running its exit transition as not present.
    const leaving = ({ children }: { children: ReactNode }) =>
      createElement(PresenceContext.Provider, { value: { isPresent: false } as never }, children);
    const { result } = renderHook(() => useAfterIdle(true), { wrapper: leaving });
    act(() => {
      window.dispatchEvent(new Event("pointermove"));
      window.dispatchEvent(new Event("pointerdown"));
      vi.advanceTimersByTime(SCENE_FALLBACK_MS * 2);
    });
    expect(result.current).toBe(false);
  });
});

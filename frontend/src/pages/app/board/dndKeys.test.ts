import type { KeyboardCoordinateGetter } from "@dnd-kit/core";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MAX_WAIT_FRAMES, holdEarlyArrows, laneCoordinates } from "./dnd";

type Context = Parameters<KeyboardCoordinateGetter>[1]["context"];

const rect = (left: number, width = 232) => ({ left, top: 0, width, height: 600, right: left + width, bottom: 600 });
const LANES = new Map([
  ["screened", rect(0)],
  ["shortlisted", rect(240)],
]);

function context(measured: boolean): Context {
  return {
    collisionRect: measured ? rect(20, 190) : null,
    droppableRects: measured ? LANES : new Map(),
    droppableContainers: { getEnabled: () => [...LANES.keys()].map((id) => ({ id })) },
  } as unknown as Context;
}

const key = (code: string) => new KeyboardEvent("keydown", { code, key: code, cancelable: true });
const at = { x: 100, y: 50 };

let frames: Array<() => void>;

beforeEach(() => {
  frames = [];
  vi.spyOn(window, "requestAnimationFrame").mockImplementation((fn) => {
    frames.push(() => fn(0));
    return frames.length;
  });
  vi.spyOn(window, "cancelAnimationFrame").mockImplementation(() => undefined);
});
afterEach(() => vi.restoreAllMocks());

describe("an arrow key before the lanes are measured", () => {
  it("moves to the next lane once the lanes are measured", () => {
    expect(laneCoordinates(key("ArrowRight"), { active: 1, currentCoordinates: at, context: context(true) } as never)).toEqual({ x: 248, y: 50 });
  });

  it("is pressed again on the next frame instead of being dropped", () => {
    const pressed: string[] = [];
    const listen = (e: KeyboardEvent) => pressed.push(e.code);
    document.addEventListener("keydown", listen);
    expect(laneCoordinates(key("ArrowRight"), { active: 1, currentCoordinates: at, context: context(false) } as never)).toBeUndefined();
    expect(pressed).toEqual([]);
    frames.shift()?.();
    expect(pressed).toEqual(["ArrowRight"]);
    // Measured by then, the replayed key moves the card.
    expect(laneCoordinates(key("ArrowRight"), { active: 1, currentCoordinates: at, context: context(true) } as never)).toEqual({ x: 248, y: 50 });
    document.removeEventListener("keydown", listen);
  });

  it("stops waiting after a second's worth of frames", () => {
    const pressed: string[] = [];
    const listen = (e: KeyboardEvent) => {
      pressed.push(e.code);
      laneCoordinates(e, { active: 1, currentCoordinates: at, context: context(false) } as never);
    };
    document.addEventListener("keydown", listen);
    laneCoordinates(key("ArrowLeft"), { active: 1, currentCoordinates: at, context: context(false) } as never);
    for (let i = 0; i < MAX_WAIT_FRAMES + 5 && frames.length; i++) frames.shift()?.();
    expect(pressed.length).toBeLessThanOrEqual(MAX_WAIT_FRAMES);
    expect(frames).toHaveLength(0);
    document.removeEventListener("keydown", listen);
  });

  it("ignores Up and Down", () => {
    expect(laneCoordinates(key("ArrowUp"), { active: 1, currentCoordinates: at, context: context(false) } as never)).toBeUndefined();
    expect(frames).toHaveLength(0);
  });
});

describe("arrow keys pressed at once after a keyboard pickup", () => {
  it("are held until the sensor listens, then pressed again in order", () => {
    vi.useFakeTimers();
    const pressed: string[] = [];
    const listen = (e: KeyboardEvent) => pressed.push(e.code);
    document.addEventListener("keydown", listen);
    holdEarlyArrows();
    const early = new KeyboardEvent("keydown", { code: "ArrowRight", key: "ArrowRight", bubbles: true, cancelable: true });
    document.dispatchEvent(early);
    expect(early.defaultPrevented).toBe(true);
    expect(pressed).toEqual([]);
    frames.shift()?.();
    frames.shift()?.();
    vi.runAllTimers();
    expect(pressed).toEqual(["ArrowRight"]);
    document.removeEventListener("keydown", listen);
    vi.useRealTimers();
  });

  it("let other keys through", () => {
    holdEarlyArrows();
    const space = new KeyboardEvent("keydown", { code: "Space", key: " ", bubbles: true, cancelable: true });
    document.dispatchEvent(space);
    expect(space.defaultPrevented).toBe(false);
  });
});

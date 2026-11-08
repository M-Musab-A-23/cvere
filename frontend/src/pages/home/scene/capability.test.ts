import { describe, expect, it, vi } from "vitest";
import { type SceneEnv, MIN_WIDTH, decideScene } from "./capability";

const good = (over: Partial<SceneEnv> = {}): SceneEnv => ({
  reducedMotion: false,
  width: 1440,
  coarsePointer: false,
  saveData: false,
  deviceMemory: 8,
  cores: 8,
  webgl: () => true,
  ...over,
});

describe("decideScene", () => {
  it("allows a capable desktop", () => {
    expect(decideScene(good(), MIN_WIDTH.hero)).toEqual({ enabled: true });
    expect(decideScene(good({ deviceMemory: undefined, cores: undefined }), MIN_WIDTH.hero)).toEqual({ enabled: true });
  });

  it.each([
    ["reduced motion", { reducedMotion: true }, "reduced-motion"],
    ["a narrow window", { width: 820 }, "narrow"],
    ["a touch device", { coarsePointer: true }, "touch"],
    ["data saver", { saveData: true }, "save-data"],
    ["little memory", { deviceMemory: 2 }, "low-end"],
    ["few cores", { cores: 2 }, "low-end"],
    ["no WebGL", { webgl: () => false }, "no-webgl"],
  ] as const)("falls back for %s", (_name, over, reason) => {
    expect(decideScene(good(over), MIN_WIDTH.hero)).toEqual({ enabled: false, reason });
  });

  it("needs a wider window for the pinned story than for the hero", () => {
    expect(decideScene(good({ width: 1100 }), MIN_WIDTH.hero).enabled).toBe(true);
    expect(decideScene(good({ width: 1100 }), MIN_WIDTH.story).enabled).toBe(false);
  });

  it("does not create a WebGL context when an earlier check already failed", () => {
    const webgl = vi.fn(() => true);
    decideScene(good({ coarsePointer: true, webgl }), MIN_WIDTH.hero);
    expect(webgl).not.toHaveBeenCalled();
  });
});

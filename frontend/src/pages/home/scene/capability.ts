// Decides whether the home page may show the 3D scene. The scene is an enhancement: phones,
// low-end devices, people who ask for less motion or less data, and browsers without WebGL get
// the static illustrations instead, and never download the 3D code at all.

export type SceneFallbackReason = "reduced-motion" | "narrow" | "touch" | "save-data" | "low-end" | "no-webgl";

export type SceneEnv = {
  reducedMotion: boolean;
  /** Viewport width in CSS pixels. */
  width: number;
  /** The primary pointer is a finger (phones and most tablets). */
  coarsePointer: boolean;
  /** The user asked the browser to save data. */
  saveData: boolean;
  /** navigator.deviceMemory in GB, when the browser reports it. */
  deviceMemory?: number;
  /** navigator.hardwareConcurrency, when the browser reports it. */
  cores?: number;
  /** Checked last, because creating a context is the costliest probe. */
  webgl: () => boolean;
};

export type SceneDecision = { enabled: true } | { enabled: false; reason: SceneFallbackReason };

/** Below these, the device is treated as low-end. Browsers that do not report a value are not. */
export const LOW_END = { memoryGb: 4, cores: 4 } as const;

/** Narrowest viewport for the hero scene (the Tailwind lg breakpoint) and for the pinned story
 *  (xl, where the two-column story fits). */
export const MIN_WIDTH = { hero: 1024, story: 1280 } as const;

export function decideScene(env: SceneEnv, minWidth: number): SceneDecision {
  if (env.reducedMotion) return { enabled: false, reason: "reduced-motion" };
  if (env.width < minWidth) return { enabled: false, reason: "narrow" };
  if (env.coarsePointer) return { enabled: false, reason: "touch" };
  if (env.saveData) return { enabled: false, reason: "save-data" };
  if ((env.deviceMemory !== undefined && env.deviceMemory < LOW_END.memoryGb) || (env.cores !== undefined && env.cores < LOW_END.cores)) {
    return { enabled: false, reason: "low-end" };
  }
  if (!env.webgl()) return { enabled: false, reason: "no-webgl" };
  return { enabled: true };
}

let webglSupport: boolean | undefined;

/** True when a WebGL context can be created. The answer is remembered. */
export function hasWebGL(): boolean {
  if (webglSupport !== undefined) return webglSupport;
  // jsdom (the unit tests) has no WebGL and logs a "not implemented" error for the probe.
  if (/jsdom/i.test(navigator.userAgent)) return (webglSupport = false);
  try {
    const canvas = document.createElement("canvas");
    const gl = (canvas.getContext("webgl2") ?? canvas.getContext("webgl")) as WebGLRenderingContext | WebGL2RenderingContext | null;
    webglSupport = !!gl;
    gl?.getExtension("WEBGL_lose_context")?.loseContext();
  } catch {
    webglSupport = false;
  }
  return webglSupport;
}

type NavigatorHints = Navigator & { deviceMemory?: number; connection?: { saveData?: boolean } };

export function readSceneEnv(): SceneEnv {
  if (typeof window === "undefined") {
    return { reducedMotion: false, width: 0, coarsePointer: false, saveData: false, webgl: () => false };
  }
  const nav = navigator as NavigatorHints;
  const matches = (q: string) => window.matchMedia?.(q).matches ?? false;
  return {
    reducedMotion: matches("(prefers-reduced-motion: reduce)"),
    width: window.innerWidth,
    coarsePointer: matches("(pointer: coarse)"),
    saveData: !!nav.connection?.saveData,
    deviceMemory: nav.deviceMemory,
    cores: nav.hardwareConcurrency,
    webgl: hasWebGL,
  };
}

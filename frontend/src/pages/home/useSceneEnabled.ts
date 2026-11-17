import { useIsPresent } from "motion/react";
import { useEffect, useState, useSyncExternalStore } from "react";
import { decideScene, readSceneEnv } from "./scene/capability";

const QUERIES = ["(prefers-reduced-motion: reduce)", "(pointer: coarse)"];

function subscribe(notify: () => void) {
  window.addEventListener("resize", notify);
  const lists = QUERIES.map((q) => window.matchMedia?.(q));
  lists.forEach((l) => l?.addEventListener?.("change", notify));
  return () => {
    window.removeEventListener("resize", notify);
    lists.forEach((l) => l?.removeEventListener?.("change", notify));
  };
}

/** True when this device and window may show the 3D scene (see scene/capability.ts for the
 *  rules). It is false on the server, in tests and in any browser that cannot do WebGL, and it
 *  follows the window as it is resized and the reduced-motion setting as it changes. */
export function useSceneEnabled(minWidth: number): boolean {
  return useSyncExternalStore(
    subscribe,
    () => decideScene(readSceneEnv(), minWidth).enabled,
    () => false
  );
}

/** The 3D scene starts on the visitor's first movement (pointer, wheel, scroll, key or touch), or
 *  this long after the page has loaded if there is none. Creating the WebGL renderer is heavy work
 *  on the main thread; doing it before then would hold up a page that is already readable. */
export const SCENE_FALLBACK_MS = 6000;
const FIRST_MOVES = ["pointermove", "pointerdown", "wheel", "scroll", "keydown", "touchstart"] as const;

/** Becomes true once the page has loaded, the browser is idle and the visitor has moved (or the
 *  fallback time has passed), so the 3D code is fetched after first paint and never competes with
 *  the content that is already visible. Stays false while `wanted` is false.
 *
 *  A page that is leaving never starts the scene: the click on a link that leaves the page is often
 *  the visitor's first movement, and loading the 3D code then would compete with the exit
 *  transition for a page that is about to go. A scene that is already running stays. */
export function useAfterIdle(wanted: boolean): boolean {
  const [idle, setIdle] = useState(false);
  const present = useIsPresent();
  const start = wanted && present;
  useEffect(() => {
    if (!start) return;
    let handle = 0;
    let timer = 0;
    let cancelled = false;
    const go = () => !cancelled && setIdle(true);
    const whenIdle = () => {
      stop();
      if (typeof window.requestIdleCallback === "function") handle = window.requestIdleCallback(go, { timeout: 2000 });
      else handle = window.setTimeout(go, 300);
    };
    const stop = () => {
      FIRST_MOVES.forEach((type) => window.removeEventListener(type, whenIdle));
      window.clearTimeout(timer);
    };
    const run = () => {
      FIRST_MOVES.forEach((type) => window.addEventListener(type, whenIdle, { once: true, passive: true }));
      timer = window.setTimeout(whenIdle, SCENE_FALLBACK_MS);
    };
    if (document.readyState === "complete") run();
    else window.addEventListener("load", run, { once: true });
    return () => {
      cancelled = true;
      stop();
      window.removeEventListener("load", run);
      if (typeof window.cancelIdleCallback === "function") window.cancelIdleCallback(handle);
      else window.clearTimeout(handle);
    };
  }, [start]);
  return wanted && idle;
}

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

/** Becomes true once the browser is idle after the page has loaded, so the 3D code is fetched
 *  after first paint and never competes with the content that is already visible. Stays false
 *  while `wanted` is false. */
export function useAfterIdle(wanted: boolean): boolean {
  const [idle, setIdle] = useState(false);
  useEffect(() => {
    if (!wanted) return;
    let handle = 0;
    let cancelled = false;
    const run = () => {
      const go = () => !cancelled && setIdle(true);
      if (typeof window.requestIdleCallback === "function") handle = window.requestIdleCallback(go, { timeout: 2000 });
      else handle = window.setTimeout(go, 300);
    };
    if (document.readyState === "complete") run();
    else window.addEventListener("load", run, { once: true });
    return () => {
      cancelled = true;
      window.removeEventListener("load", run);
      if (typeof window.cancelIdleCallback === "function") window.cancelIdleCallback(handle);
      else window.clearTimeout(handle);
    };
  }, [wanted]);
  return wanted && idle;
}

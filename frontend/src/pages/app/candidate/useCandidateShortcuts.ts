import { useEffect } from "react";

/** One handler per key. */
export type ShortcutMap = Record<string, () => void>;

/** J, K, S, R and ? work anywhere on the page except while typing in a field or while a dialog is
 *  open, and never with a modifier key held, so they do not clash with the browser's shortcuts. */
export function useCandidateShortcuts(actions: ShortcutMap) {
  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.metaKey || event.ctrlKey || event.altKey) return;
      const target = event.target as HTMLElement | null;
      if (target && (/^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName) || target.isContentEditable)) return;
      if (document.querySelector('[role="dialog"]')) return;
      const action = actions[event.key];
      if (action) {
        event.preventDefault();
        action();
      }
    }
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [actions]);
}

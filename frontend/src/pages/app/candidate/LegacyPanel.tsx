import type { ReactNode } from "react";

/** A tab that has not been restyled yet. It keeps its own look on a light surface inside the new
 *  page, so nothing is unreadable on the dark panel. */
export function LegacyPanel({ children }: { children: ReactNode }) {
  return <div className="app-legacy p-ds-md">{children}</div>;
}

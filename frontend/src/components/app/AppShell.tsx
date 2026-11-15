import type { ReactNode } from "react";
import { cn } from "../../utils/cn";
import { AppSidebar } from "./AppSidebar";
import { AppTopBar } from "./AppTopBar";
import type { NavCounts } from "./nav";
import type { ModelStatus } from "./useModelStatus";

type Props = {
  user: { name: string; role: string };
  counts?: NavCounts;
  model: ModelStatus | null;
  onSignOut: () => void;
  /** A page that has not been restyled yet. It sits on a light surface so its own colours stay
   *  readable, and keeps the old stylesheet rules. Remove with the last such page. */
  legacy?: boolean;
  children: ReactNode;
};

/** The staff workspace: the gradient page with the sidebar at the left, then a column with the
 *  top bar and one glass panel for the page. The panel scrolls inside itself, not the page. */
export function AppShell({ user, counts, model, onSignOut, legacy = false, children }: Props) {
  return (
    <div className="flex h-dvh gap-4 overflow-hidden bg-canvas bg-[image:var(--page-gradient)] p-4 font-body text-ink">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:rounded-full focus:bg-action focus:px-4 focus:py-2 focus:text-label-m focus:text-ink-on-action"
      >
        Skip to content
      </a>
      <AppSidebar user={user} counts={counts} onSignOut={onSignOut} />
      <div className="flex min-w-0 flex-1 flex-col gap-4">
        <AppTopBar user={user} model={model} />
        <main
          id="main"
          tabIndex={-1}
          className={cn("glass-panel min-h-0 flex-1 overflow-y-auto p-6 outline-none", !legacy && "ds")}
        >
          {legacy ? <div className="app-legacy">{children}</div> : children}
        </main>
      </div>
    </div>
  );
}

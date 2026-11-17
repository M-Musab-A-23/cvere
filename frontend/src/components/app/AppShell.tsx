import { useEffect, useId, useState, type ReactNode } from "react";
import { useLocation } from "react-router-dom";
import { AppSidebar } from "./AppSidebar";
import { AppTopBar } from "./AppTopBar";
import { Drawer } from "./Drawer";
import type { NavCounts } from "./nav";
import { useMediaQuery } from "./useMediaQuery";
import type { ModelStatus } from "./useModelStatus";

/** At this width and below the sidebar shows icons only; at the second it becomes a drawer. */
export const COLLAPSE_QUERY = "(max-width: 1024px)";
export const DRAWER_QUERY = "(max-width: 768px)";

type Props = {
  user: { name: string; role: string };
  counts?: NavCounts;
  model: ModelStatus | null;
  onSignOut: () => void;
  children: ReactNode;
};

/** The staff workspace: the gradient page with the sidebar at the left, then a column with the
 *  top bar and one glass panel for the page. The panel scrolls inside itself, not the page. */
export function AppShell({ user, counts, model, onSignOut, children }: Props) {
  const collapsed = useMediaQuery(COLLAPSE_QUERY);
  const drawerMode = useMediaQuery(DRAWER_QUERY);
  const [menuOpen, setMenuOpen] = useState(false);
  const drawerId = useId();
  const { pathname } = useLocation();

  // A link in the drawer ends it, and so does growing the window to where the sidebar fits.
  useEffect(() => setMenuOpen(false), [pathname, drawerMode]);

  return (
    <div className="flex h-dvh gap-4 overflow-hidden bg-canvas bg-[image:var(--page-gradient)] p-4 font-body text-ink">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:rounded-full focus:bg-action focus:px-4 focus:py-2 focus:text-label-m focus:text-ink-on-action"
      >
        Skip to content
      </a>
      {!drawerMode && <AppSidebar user={user} counts={counts} onSignOut={onSignOut} collapsed={collapsed} />}
      {drawerMode && (
        <Drawer open={menuOpen} onClose={() => setMenuOpen(false)} id={drawerId} label="Menu">
          <AppSidebar user={user} counts={counts} onSignOut={onSignOut} className="h-full" />
        </Drawer>
      )}
      <div className="flex min-w-0 flex-1 flex-col gap-4">
        <AppTopBar
          user={user}
          model={model}
          onOpenMenu={drawerMode ? () => setMenuOpen(true) : undefined}
          menuOpen={menuOpen}
          menuControls={drawerId}
        />
        {/* The panel scrolls by itself, so it is in the tab order with a name: a keyboard user can
            scroll a page that has nothing focusable in it. The skip link moves focus here too. The
            space for its scrollbar is always kept, so a page that fits does not shift sideways
            against one that scrolls. */}
        <main
          id="main"
          tabIndex={0}
          aria-label="Main content"
          className="ds glass-panel focus-ring min-h-0 flex-1 overflow-y-auto p-6 [scrollbar-gutter:stable] focus-visible:outline-offset-[-2px]"
        >
          {children}
        </main>
      </div>
    </div>
  );
}

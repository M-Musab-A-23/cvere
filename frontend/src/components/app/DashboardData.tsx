import { createContext, useContext, useEffect, useMemo, type ReactNode } from "react";
import { api } from "../../api.js";
import useLoad from "../../utils/useLoad.js";
import type { Dashboard } from "../../types/api";

const POLL_MS = 10000;

export type DashboardState = {
  data: Dashboard | null;
  error: (Error & { status?: number }) | null;
  loading: boolean;
  reload: () => void;
  /** Ask again after an error: shows loading at once. */
  retry: () => void;
};

const Ctx = createContext<DashboardState | null>(null);

/** Loads GET /api/dashboard once for the workspace and refreshes it while the page is open. The
 *  sidebar counts and the dashboard page read the same answer. Only staff may call it, so for
 *  anyone else nothing is requested and the state stays empty. */
export function DashboardProvider({ enabled, children }: { enabled: boolean; children: ReactNode }) {
  const load = useLoad<Dashboard | null>(() => (enabled ? (api.dashboard() as Promise<Dashboard>) : Promise.resolve(null)), [enabled]);
  const { reload, retry } = load;
  useEffect(() => {
    if (!enabled) return;
    const timer = setInterval(reload, POLL_MS);
    return () => clearInterval(timer);
  }, [enabled, reload]);
  const value = useMemo<DashboardState>(
    () => ({ data: load.data, error: load.error, loading: enabled && load.loading, reload, retry }),
    [load.data, load.error, load.loading, enabled, reload, retry]
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

const noop = () => undefined;

/** Asks for the sidebar counts again after an action changes them. Outside the workspace (in a test
 *  that renders one page) there is nothing to refresh. */
export function useRefreshCounts(): () => void {
  return useContext(Ctx)?.reload ?? noop;
}

export function useDashboardData(): DashboardState {
  const value = useContext(Ctx);
  if (!value) throw new Error("useDashboardData must be used inside DashboardProvider");
  return value;
}

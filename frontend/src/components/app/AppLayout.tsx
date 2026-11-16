import { useEffect } from "react";
import { STAFF, useAuth } from "../../auth/AuthContext.jsx";
import { preloadStaffPages } from "../../staffPages.js";
import { PageTransition } from "../PageTransition";
import { ToastProvider } from "../ui/Toast";
import { AppShell } from "./AppShell";
import { DashboardProvider, useDashboardData } from "./DashboardData";
import type { NavCounts } from "./nav";
import { useModelStatus } from "./useModelStatus";

/** Counts for the sidebar, only from numbers GET /api/dashboard already returns. */
export function countsFrom(data: ReturnType<typeof useDashboardData>["data"]): NavCounts {
  if (!data) return {};
  const counts: NavCounts = { jobs: data.jobs.length };
  if (data.attention.offers_awaiting_approval) counts.approvals = data.attention.offers_awaiting_approval.length;
  if (data.attention.review_requests) counts.reviews = data.attention.review_requests.length;
  return counts;
}

function Shell() {
  const { user, logout } = useAuth();
  const { data } = useDashboardData();
  const model = useModelStatus();
  if (!user) return null; // RequireAuth sends a signed-out visitor to /login before this renders
  return (
    <AppShell
      user={{ name: user.full_name, role: user.role }}
      counts={countsFrom(data)}
      model={model}
      onSignOut={logout}
    >
      <PageTransition />
    </AppShell>
  );
}

/** The layout of every staff route: the app shell around the page. */
export default function AppLayout() {
  const { user } = useAuth();
  useEffect(() => preloadStaffPages(), []);
  return (
    <DashboardProvider enabled={STAFF.includes(user?.role ?? "")}>
      <ToastProvider>
        <Shell />
      </ToastProvider>
    </DashboardProvider>
  );
}

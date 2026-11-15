import { useLocation } from "react-router-dom";
import { STAFF, useAuth } from "../../auth/AuthContext.jsx";
import { PageTransition } from "../PageTransition";
import { ToastProvider } from "../ui/Toast";
import { AppShell } from "./AppShell";
import { DashboardProvider, useDashboardData } from "./DashboardData";
import { isRestyledPath, type NavCounts } from "./nav";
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
  const { pathname } = useLocation();
  if (!user) return null; // RequireAuth sends a signed-out visitor to /login before this renders
  // Only the dashboard and the pipeline board have been restyled; the other pages keep their own
  // look until stages 3 and 4.
  const legacy = !isRestyledPath(pathname);
  return (
    <AppShell
      user={{ name: user.full_name, role: user.role }}
      counts={countsFrom(data)}
      model={model}
      onSignOut={logout}
      legacy={legacy}
    >
      <PageTransition />
    </AppShell>
  );
}

/** The layout of every staff route: the app shell around the page. */
export default function AppLayout() {
  const { user } = useAuth();
  return (
    <DashboardProvider enabled={STAFF.includes(user?.role ?? "")}>
      <ToastProvider>
        <Shell />
      </ToastProvider>
    </DashboardProvider>
  );
}

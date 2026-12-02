// The staff workspace pages, each in its own chunk. A visitor to the public site downloads none of
// them; a signed-in person loads the shell first, then the rest in the background so that moving
// between pages is instant and the page enter animation runs on the page, not on a loading line.

export const loaders = {
  ChangePassword: () => import("./pages/auth/ChangePasswordPage.tsx"),
  AppLayout: () => import("./components/app/AppLayout.tsx"),
  Dashboard: () => import("./pages/dashboard/Dashboard.tsx"),
  JobsList: () => import("./pages/app/jobs/JobsList.tsx"),
  NewJob: () => import("./pages/app/jobs/NewJob.tsx"),
  JobPage: () => import("./pages/app/jobs/JobPage.tsx"),
  BoardPage: () => import("./pages/app/board/BoardPage.tsx"),
  PipelinePage: () => import("./pages/app/board/PipelinePage.tsx"),
  CandidatePage: () => import("./pages/app/candidate/CandidatePage.tsx"),
  MyInterviews: () => import("./pages/app/interviews/mine/MyInterviews.tsx"),
  InterviewPage: () => import("./pages/app/interviews/detail/InterviewPage.tsx"),
  Approvals: () => import("./pages/app/approvals/Approvals.tsx"),
  ReviewRequests: () => import("./pages/app/reviews/ReviewRequests.tsx"),
  Activity: () => import("./pages/app/activity/Activity.tsx"),
  Fairness: () => import("./pages/app/fairness/Fairness.tsx"),
  Users: () => import("./pages/app/users/Users.tsx"),
  DataRetention: () => import("./pages/app/retention/DataRetention.tsx"),
  NotFound: () => import("./pages/app/NotFound.tsx"),
};

/** Loads every staff page in the background, when the browser is idle. */
export function preloadStaffPages() {
  const run = () => Object.values(loaders).forEach((load) => load().catch(() => undefined));
  if (typeof window === "undefined") return;
  if ("requestIdleCallback" in window) window.requestIdleCallback(run, { timeout: 3000 });
  else window.setTimeout(run, 1000);
}

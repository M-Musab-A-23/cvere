import type { IconName } from "../ui/Icon";

export type Role = "admin" | "recruiter" | "interviewer";

export type NavEntry = {
  /** Stable key, also used to look up a count. */
  id: string;
  to: string;
  label: string;
  icon: IconName;
  /** Roles that may open the page. Matches the role checks in App.jsx. */
  roles: readonly Role[];
  /** Match the exact path only, so /app does not stay active on every page below it. */
  end?: boolean;
  /** Decides from the path whether the item is current, for a page that lives under another
   *  item's path. Without it the item is current on its own path and below. */
  active?: (pathname: string) => boolean;
};

export type NavSection = { title: string; items: readonly NavEntry[] };

const STAFF = ["admin", "recruiter"] as const;
const ALL = ["admin", "recruiter", "interviewer"] as const;
const ADMIN = ["admin"] as const;

const BOARD_PATH = /^\/app\/jobs\/[^/]+\/board\/?$/;
const CANDIDATE_PATH = /^\/app\/candidates\/[^/]+\/?$/;

/** True for the board of one job, /app/jobs/:jobId/board. */
export const isBoardPath = (pathname: string) => BOARD_PATH.test(pathname);

/** True for the page of one candidate, /app/candidates/:applicationId. */
export const isCandidatePath = (pathname: string) => CANDIDATE_PATH.test(pathname);

const JOB_PATH = /^\/app\/jobs(\/new|\/[^/]+)?$/;
const INTERVIEW_PATH = /^\/app\/interviews(\/[^/]+)?$/;
const RESTYLED = new Set(["/app", "/app/pipeline", "/app/approvals", "/app/reviews", "/app/fairness", "/app/users", "/app/retention", "/app/activity"]);

/** True for the pages that have the new look: the dashboard, the pipeline, the jobs, the board of a
 *  job and a candidate. The others are shown inside the legacy wrapper until they are restyled. */
export function isRestyledPath(pathname: string): boolean {
  const path = pathname.replace(/\/+$/, "");
  return RESTYLED.has(path) || JOB_PATH.test(path) || INTERVIEW_PATH.test(path) || isBoardPath(path) || isCandidatePath(path);
}

/** The workspace navigation, in the order the sidebar shows it. An item whose page does not exist
 *  yet (Evaluation) is not listed. */
export const NAV: readonly NavSection[] = [
  {
    title: "Workspace",
    items: [
      { id: "dashboard", to: "/app", label: "Dashboard", icon: "dashboard", roles: STAFF, end: true },
      {
        id: "jobs",
        to: "/app/jobs",
        label: "Jobs",
        icon: "briefcase",
        roles: ALL,
        // The board of a job is under /app/jobs but has its own item.
        active: (path) => (path === "/app/jobs" || path.startsWith("/app/jobs/")) && !isBoardPath(path),
      },
      { id: "activity", to: "/app/activity", label: "Activity", icon: "activity", roles: STAFF },
    ],
  },
  {
    title: "Hiring",
    items: [
      {
        id: "pipeline",
        to: "/app/pipeline",
        label: "Pipeline board",
        icon: "board",
        roles: STAFF,
        // A candidate is opened from the board, so the board stays the current item.
        active: (path) => path === "/app/pipeline" || isBoardPath(path) || isCandidatePath(path),
      },
      { id: "interviews", to: "/app/interviews", label: "Interviews", icon: "calendar", roles: ALL },
      { id: "reviews", to: "/app/reviews", label: "Review requests", icon: "message", roles: STAFF },
      { id: "approvals", to: "/app/approvals", label: "Approvals", icon: "shield-check", roles: ADMIN },
    ],
  },
  {
    title: "Insight",
    items: [{ id: "fairness", to: "/app/fairness", label: "Fairness", icon: "scale", roles: ADMIN }],
  },
  {
    title: "Admin",
    items: [
      { id: "users", to: "/app/users", label: "Users", icon: "users", roles: ADMIN },
      { id: "retention", to: "/app/retention", label: "Data retention", icon: "lock", roles: ADMIN },
    ],
  },
];

export type NavCounts = Partial<Record<string, number>>;

export type VisibleSection = {
  title: string;
  items: Array<NavEntry & { count?: number }>;
};

/** The sections a role may see, without empty ones, with the counts that are known. */
export function navFor(role: string | undefined, counts: NavCounts = {}): VisibleSection[] {
  return NAV.map((section) => ({
    title: section.title,
    items: section.items
      .filter((item) => (item.roles as readonly string[]).includes(role ?? ""))
      .map((item) => ({ ...item, count: counts[item.id] })),
  })).filter((section) => section.items.length > 0);
}

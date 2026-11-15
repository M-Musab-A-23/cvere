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

/** The workspace navigation, in the order the sidebar shows it. An item whose page does not exist
 *  yet (Evaluation) or that needs a job to open (the pipeline board) is not listed. */
export const NAV: readonly NavSection[] = [
  {
    title: "Workspace",
    items: [
      { id: "dashboard", to: "/app", label: "Dashboard", icon: "dashboard", roles: STAFF, end: true },
      { id: "jobs", to: "/app/jobs", label: "Jobs", icon: "briefcase", roles: ALL },
      { id: "activity", to: "/app/activity", label: "Activity", icon: "activity", roles: STAFF },
    ],
  },
  {
    title: "Hiring",
    items: [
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

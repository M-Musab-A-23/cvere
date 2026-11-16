export type JobTab = "overview" | "rubric" | "applications" | "ranking" | "interviews";

export type JobTabDef = { id: JobTab; label: string };

export const STAFF_JOB_TABS: JobTabDef[] = [
  { id: "overview", label: "Overview" },
  { id: "rubric", label: "Rubric" },
  { id: "applications", label: "Applications" },
  { id: "ranking", label: "Ranking" },
  { id: "interviews", label: "Interviews" },
];

/** Interviewers see the candidates of a job in the interview stages, nothing of the rubric or the
 *  ranking. */
export const INTERVIEWER_JOB_TABS: JobTabDef[] = [{ id: "applications", label: "Applications" }];

export function jobTabsFor(staff: boolean): JobTabDef[] {
  return staff ? STAFF_JOB_TABS : INTERVIEWER_JOB_TABS;
}

/** The tab named in ?tab=, or the first tab when the name is missing or unknown. */
export function resolveJobTab(tabs: readonly JobTabDef[], requested: string | null): JobTab {
  return tabs.find((t) => t.id === requested)?.id ?? tabs[0].id;
}

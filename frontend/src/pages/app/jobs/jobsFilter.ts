import type { BadgeTone } from "../../../components/ui/Badge";
import type { Job, JobStatus } from "./types";

export type StatusFilter = "all" | JobStatus;

export const STATUS_FILTERS: Array<{ value: StatusFilter; label: string }> = [
  { value: "all", label: "All" },
  { value: "draft", label: "Draft" },
  { value: "open", label: "Open" },
  { value: "closed", label: "Closed" },
];

export const JOB_STATUS_LABELS: Record<JobStatus, string> = { draft: "Draft", open: "Open", closed: "Closed" };

/** A draft is work in progress and a closed job is simply over: neither is a failure. */
export const JOB_STATUS_TONES: Record<JobStatus, BadgeTone> = { draft: "neutral", open: "success", closed: "neutral" };

/** The jobs with the chosen status whose title contains the search text, ignoring case. The order
 *  the server sent is kept. */
export function filterJobs(jobs: readonly Job[], status: StatusFilter, search: string): Job[] {
  const text = search.trim().toLowerCase();
  return jobs.filter((job) => (status === "all" || job.status === status) && (!text || job.title.toLowerCase().includes(text)));
}

/** How many jobs have each status, for the filter labels. */
export function countByStatus(jobs: readonly Job[]): Record<StatusFilter, number> {
  const counts: Record<StatusFilter, number> = { all: jobs.length, draft: 0, open: 0, closed: 0 };
  for (const job of jobs) counts[job.status] += 1;
  return counts;
}

import type { JobSummary } from "./types";

function stamp(job: JobSummary): number {
  const time = Date.parse(job.published_at ?? job.created_at);
  return Number.isNaN(time) ? 0 : time;
}

/** The open jobs, newest first. The server keeps no "updated" time for a job, so the time it was
 *  published (or created, for a job without one) stands for it. */
export function openJobs(jobs: readonly JobSummary[]): JobSummary[] {
  return jobs.filter((j) => j.status === "open").sort((a, b) => stamp(b) - stamp(a) || b.id - a.id);
}

/** The job /app/pipeline opens: the most recent open one, or undefined when none is open. */
export function latestOpenJob(jobs: readonly JobSummary[]): JobSummary | undefined {
  return openJobs(jobs)[0];
}

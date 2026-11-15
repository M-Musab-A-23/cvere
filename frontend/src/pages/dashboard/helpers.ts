import type { Dashboard, DashboardAttention, DashboardJob } from "../../types/api";

export const FLAG_LABELS: Record<string, string> = {
  must_have_gap: "Must-have gap",
  ownership_check: "Ownership check",
  contradicted_claim: "Contradicted claim",
};

export const KIND_LABELS: Record<string, string> = {
  parse: "Reading a CV",
  rubric: "Generating a rubric",
  verify: "Verifying claims",
  assess: "Assessing a CV",
  rank: "Ranking",
  interview_kit: "Preparing an interview kit",
  expire_offers: "Checking offer deadlines",
};

/** "Good morning", "Good afternoon" or "Good evening" for the hour of the day. */
export function greeting(date: Date): string {
  const hour = date.getHours();
  if (hour < 12) return "Good morning";
  if (hour < 18) return "Good afternoon";
  return "Good evening";
}

/** The part of a full name to greet someone with. */
export function firstName(fullName: string | undefined): string {
  return (fullName ?? "").trim().split(/\s+/)[0] ?? "";
}

/** "Sunday 8 November". */
export function longDate(date: Date): string {
  return date.toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" });
}

export function closingText(days: number | null | undefined): string {
  if (days == null) return "No closing date";
  if (days < 0) return `Closed ${-days} ${-days === 1 ? "day" : "days"} ago`;
  if (days === 0) return "Closes today";
  return `Closes in ${days} ${days === 1 ? "day" : "days"}`;
}

/** The number of things on the "Needs attention" list for this role. */
export function attentionCount(attention: DashboardAttention): number {
  return (
    (attention.offers_awaiting_approval?.length ?? 0) +
    (attention.fairness_flags?.length ?? 0) +
    (attention.review_requests?.length ?? 0) +
    (attention.against_panel?.length ?? 0) +
    (attention.old_holds?.length ?? 0) +
    attention.rubrics.length +
    attention.flagged.length +
    attention.parse_failed.length +
    attention.failed_jobs.length
  );
}

const sum = (jobs: DashboardJob[], pick: (job: DashboardJob) => number) => jobs.reduce((n, job) => n + pick(job), 0);

/** The figures on the stat cards, all derived from what GET /api/dashboard returns. */
export function stats(data: Dashboard) {
  const { jobs } = data;
  return {
    openJobs: jobs.length,
    closingThisWeek: jobs.filter((j) => j.days_until_closing != null && j.days_until_closing >= 0 && j.days_until_closing <= 7).length,
    applications: sum(jobs, (j) => j.total),
    awaitingDecision: sum(jobs, (j) => j.counts.screened),
    suggested: sum(jobs, (j) => j.suggested_undecided),
    reviewRequests: data.attention.review_requests?.length ?? 0,
  };
}

/** Candidates per stage across all open jobs, in pipeline order. "Later stages" is everything
 *  from the interview onwards, which the dashboard does not split any further. */
export function pipeline(jobs: DashboardJob[]) {
  return [
    { key: "applied", label: "Applied", count: sum(jobs, (j) => j.counts.applied) },
    { key: "screened", label: "Screened", count: sum(jobs, (j) => j.counts.screened) },
    { key: "shortlisted", label: "Shortlisted", count: sum(jobs, (j) => j.counts.shortlisted) },
    { key: "later", label: "Later stages", count: sum(jobs, (j) => j.counts.later) },
    { key: "rejected", label: "Rejected", count: sum(jobs, (j) => j.counts.rejected) },
  ] as const;
}

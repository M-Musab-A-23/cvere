import type { BadgeTone } from "../../../../components/ui/Badge";
import { formatDay } from "../../../../utils/time.js";

export type MyInterview = {
  id: number;
  label: string;
  stage: string;
  job_title: string;
  starts_at: string;
  ends_at: string;
  kit_ready: boolean;
  scorecard_status: "draft" | "submitted" | null;
};

export type MyInterviewsData = { time_zone: string; today: MyInterview[]; upcoming: MyInterview[]; past: MyInterview[] };

export const SCORECARD_LABELS: Record<string, string> = { draft: "Scorecard draft", submitted: "Scorecard submitted" };

/** Where the interviewer's own scorecard stands. A missing one is not a failure, so it is neutral. */
export function scorecardBadge(status: MyInterview["scorecard_status"]): { label: string; tone: BadgeTone } {
  if (status === "submitted") return { label: SCORECARD_LABELS.submitted, tone: "success" };
  if (status === "draft") return { label: SCORECARD_LABELS.draft, tone: "info" };
  return { label: "No scorecard yet", tone: "neutral" };
}

/** The interviews by day in the given time zone, keeping their order. Upcoming days run soonest
 *  first and past days latest first, as the server sends them. */
export function groupByDay(rows: readonly MyInterview[], zone: string): Array<{ day: string; rows: MyInterview[] }> {
  const groups: Array<{ day: string; rows: MyInterview[] }> = [];
  for (const row of rows) {
    const day = formatDay(row.starts_at, zone) as string;
    const last = groups[groups.length - 1];
    if (last && last.day === day) last.rows.push(row);
    else groups.push({ day, rows: [row] });
  }
  return groups;
}

/** Today's interviews count as upcoming; the rest stay where the server put them. */
export function split(data: MyInterviewsData): { upcoming: MyInterview[]; past: MyInterview[] } {
  return { upcoming: [...data.today, ...data.upcoming], past: data.past };
}

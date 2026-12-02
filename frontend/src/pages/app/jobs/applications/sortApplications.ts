// The rows of a job's application list and how they sort.

import type { ParseFlag } from "../../../../utils/parseFlags";

export type ApplicationRow = {
  id: number;
  created_at: string | null;
  stage: string;
  parse_status: string;
  parse_error?: string | null;
  assessment_status: string | null;
  overall_fit: number | null;
  coverage: number | null;
  fit_adjusted: number | null;
  flag_count: number;
  verification_status: string | null;
  externally_supported: number;
  job_status?: string | null;
  job_kind?: string | null;
  queue_position?: number | null;
  /** What the security checks found while reading the CV. Absent until the server sends it. */
  parse_flags?: Pick<ParseFlag, "severity">[];
};

export type SortKey = "code" | "stage" | "fit" | "coverage" | "applied";
export type SortDirection = "ascending" | "descending";
export type Sort = { key: SortKey; direction: SortDirection };

/** The list starts with the highest evidence-adjusted fit, as before. */
export const DEFAULT_SORT: Sort = { key: "fit", direction: "descending" };

const STAGE_ORDER = ["screened", "shortlisted", "interview_scheduled", "interviewed", "decision_pending", "on_hold", "offered", "hired", "offer_declined", "rejected", "withdrawn"];

/** Highest evidence-adjusted fit first; applications without a score go last, newest first. */
export function sortByFit<T extends Pick<ApplicationRow, "fit_adjusted" | "created_at" | "id">>(rows: readonly T[]): T[] {
  return [...rows].sort((a, b) => {
    const x = a.fit_adjusted ?? -1;
    const y = b.fit_adjusted ?? -1;
    if (x !== y) return y - x;
    return String(b.created_at ?? "").localeCompare(String(a.created_at ?? "")) || b.id - a.id;
  });
}

function value(row: ApplicationRow, key: SortKey): number | string {
  switch (key) {
    case "code":
      return row.id;
    case "stage": {
      const i = STAGE_ORDER.indexOf(row.stage);
      return i === -1 ? STAGE_ORDER.length : i;
    }
    case "fit":
      return row.fit_adjusted ?? -1;
    case "coverage":
      return row.coverage ?? -1;
    case "applied":
      return row.created_at ?? "";
  }
}

/** The rows sorted by one column. Ties keep the fit order, so the list never jumps about. */
export function sortApplications(rows: readonly ApplicationRow[], sort: Sort): ApplicationRow[] {
  const base = sortByFit(rows);
  if (sort.key === "fit" && sort.direction === "descending") return base;
  const sign = sort.direction === "ascending" ? 1 : -1;
  return base
    .map((row, i) => ({ row, i }))
    .sort((a, b) => {
      const x = value(a.row, sort.key);
      const y = value(b.row, sort.key);
      const cmp = typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y));
      return cmp !== 0 ? sign * cmp : a.i - b.i;
    })
    .map(({ row }) => row);
}

/** Clicking the sorted column flips it; another column starts descending for numbers and dates. */
export function nextSort(current: Sort, key: SortKey): Sort {
  if (current.key === key) return { key, direction: current.direction === "ascending" ? "descending" : "ascending" };
  return { key, direction: key === "code" || key === "stage" ? "ascending" : "descending" };
}

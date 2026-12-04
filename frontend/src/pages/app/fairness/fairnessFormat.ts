// How the fairness figures are written. Every number comes from GET /api/fairness/jobs/:id as is.

export const VERDICTS: Record<string, string> = {
  no_gap: "No gap was flagged overall at this step.",
  explained_by_fit:
    "Within each fit band the rates are alike: the overall gap goes with a difference in CV fit between the groups. Look at the evidence and the rubric rather than the shortlisting decisions.",
  persists_within_bands: "The gap is there between candidates of similar fit: look at the shortlisting decisions themselves.",
  cannot_tell: "No fit band has two groups of 10 or more, so the bands cannot tell whether fit explains the gap.",
};

/** The band a ratio is compared against: the four-fifths rule, from 0.8 to 1.25. */
export const BAND_LOW = 0.8;
export const BAND_HIGH = 1.25;
export const SCALE_MAX = 1.25;

export function pct(value: number | null | undefined): string {
  return value === null || value === undefined ? "–" : `${Math.round(value * 1000) / 10}%`;
}

export function num(value: number | null | undefined, places = 2): string {
  return value === null || value === undefined ? "–" : value.toFixed(places);
}

export function pValue(p: number | null | undefined): string {
  if (p === null || p === undefined) return "–";
  return p < 0.001 ? "< 0.001" : p.toFixed(3);
}

/** Where a ratio sits on the 0 to 1.25 scale, as a percentage of its width. */
export function scalePosition(ratio: number): number {
  return (Math.min(Math.max(ratio, 0), SCALE_MAX) / SCALE_MAX) * 100;
}

export type GroupRow = {
  group: string;
  suppressed?: boolean;
  considered: number;
  selected: number;
  rate: number | null;
  impact_ratio: number | null;
  outside_band: boolean;
  highest?: boolean;
  p_value: number | null;
  significant?: boolean;
  mean_fit: number | null;
  fit_count: number;
  mean_interview_level: number | null;
  interview_count: number;
};

export type BandCheck = {
  verdict: string;
  without_fit: number;
  bands: Array<{ band: string; groups: GroupRow[] }>;
};

export type AttributeEntry = {
  attribute: string;
  label: string;
  /** "self_id" for the voluntary answers, "cv" for groups read from the parsed CV. */
  source?: "self_id" | "cv";
  status: string;
  flags: unknown[];
  groups: GroupRow[];
  prefer_not: { suppressed: boolean; count: number };
  bands?: BandCheck | null;
};

export type Flag = {
  transition: string;
  transition_label: string;
  attribute: string;
  attribute_label: string;
  group: string;
  impact_ratio: number | null;
  p_value: number | null;
  band_verdict?: string | null;
};

export type Report = {
  applicants: number;
  response_rate: number | null;
  generated_at: string | null;
  group_labels: Record<string, string>;
  flags: Flag[];
  transitions: Array<{ key: string; label: string; considered: number; pending: number; attributes: AttributeEntry[] }>;
};

export type JobSummary = { job_id: number; title: string; flag_count: number };

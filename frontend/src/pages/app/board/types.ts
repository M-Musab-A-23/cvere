// The shapes GET /api/jobs/{id}/board returns, and the job list the switcher reads.
import type { ParseFlag } from "../../../utils/parseFlags";

export type Stage =
  | "applied"
  | "screened"
  | "shortlisted"
  | "rejected"
  | "interview_scheduled"
  | "interviewed"
  | "decision_pending"
  | "offered"
  | "hired"
  | "offer_declined"
  | "on_hold";

export type Decision = "shortlist" | "reject" | "undo" | "undo_reject";

export type Column = {
  key: string;
  label: string;
  stages: string[];
  disabled: boolean;
  /** False for Interview and Decision: nothing is dropped there. Absent means droppable. */
  droppable?: boolean;
  sub_labels?: Record<string, string>;
  note?: string;
};

/** One stage change the server accepts: the same table the decision endpoints check. */
export type Move = {
  decision: Decision;
  from: string;
  to: string;
  always_needs_reason: boolean;
};

export type Card = {
  application_id: number;
  /** The blinded reference, for example CV-000012. Never the candidate's name. */
  label: string;
  stage: string;
  tier: string | null;
  rank: number | null;
  fit_adjusted: number | null;
  /** Share of rubric dimensions with enough evidence, 0 to 1. */
  coverage: number | null;
  flags: string[];
  suggested: boolean;
  consider_with_gaps: boolean;
  gaps: string[];
  note_count: number;
  assessment_status: string | null;
  /** What the security checks found while reading the CV. Absent until the server sends it. */
  parse_flags?: Pick<ParseFlag, "severity">[];
};

export type BoardData = {
  job: { id: number; title: string; status: string };
  snapshot_id: number | null;
  columns: Column[];
  moves: Move[];
  min_reason: number;
  cards: Card[];
};

/** The fields of GET /api/jobs the board uses. */
export type JobSummary = {
  id: number;
  title: string;
  status: "draft" | "open" | "closed";
  created_at: string;
  published_at: string | null;
};

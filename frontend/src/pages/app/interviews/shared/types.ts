// The shapes of the interview responses. They mirror backend/app/schemas.py.

export type Recommendation = "strong_no" | "no" | "yes" | "strong_yes";

export type KitQuestion = {
  id: string;
  text: string;
  purpose: string;
  claim_id?: string | null;
  claim_text?: string | null;
  strong_answer?: string | null;
  source?: string;
};

export type KitDimension = {
  key: string;
  name: string;
  anchors?: Record<string, string>;
  questions: KitQuestion[];
};

export type Kit = {
  id: number;
  status: "generating" | "ready" | "failed";
  version: number;
  source: string;
  seconds?: number | null;
  stale?: boolean;
  error?: string | null;
  job_status?: string | null;
  queue_position?: number | null;
  dimensions: KitDimension[];
  notes?: string[];
};

export type Rating = { level: number | null; not_assessed: boolean; notes: string };

export type ScorecardDraft = {
  ratings: Record<string, Rating>;
  recommendation: Recommendation | null;
  summary: string;
};

export type SavedScorecard = Partial<ScorecardDraft> & {
  status?: "draft" | "submitted";
  unlock_reason?: string | null;
  unlocked_by?: string | null;
};

export type ScorecardDimension = {
  key: string;
  name: string;
  description?: string;
  anchors: Array<{ level: number; description: string }>;
};

export type BiasWarning = { where: string; term: string; kind: string };

export type SubmitOutcome = { submitted: boolean; message?: string; warnings: BiasWarning[] };

export type PlanDimension = { key: string; name: string; interview?: boolean; must_have?: boolean };

export type StageDraft = {
  name: string;
  position?: number;
  duration_minutes: number | string;
  dimension_keys: string[];
  interviewer_ids: number[];
};

export type Person = { id: number; full_name: string; email?: string };

// The shapes of the responses the candidate page reads. They mirror backend/app/schemas.py
// (application, assessment, verification) and the ranking items from agents/ranking/rank.py.
import type { ParseFlag } from "../../../utils/parseFlags";
import type { BoardData } from "../board/types";

export type Application = {
  id: number;
  job_id: number;
  stage: string;
  created_at: string | null;
  parse_status: "parsed" | "partial" | "pending" | "failed";
  parse_error: string | null;
  /** How the original file can be shown: a PDF inline, a Word file only as a download. */
  cv_format?: "pdf" | "docx";
  job_status: string | null;
  job_kind: string | null;
  queue_position: number | null;
  /** The parsed profile; its links may be blocked by the security checks. */
  profile?: Record<string, unknown> | null;
  /** What the security checks found while reading the CV. Absent until the server sends it. */
  parse_flags?: ParseFlag[];
};

export type Verdict = "supported" | "partly_supported" | "contradicted" | "unverifiable" | "unchecked";

export type Flag = { type: string; detail?: string; claim_id?: string; dimension_key?: string };

export type Evidence = {
  id: number;
  claim_id: string | null;
  section: string | null;
  text: string;
  source: string | null;
  verdict: Verdict;
  confidence: number | null;
  reason: string | null;
  verified_by: string[] | string | null;
  externally_supported: boolean;
  notes: string[];
};

export type Dimension = {
  dimension_key: string;
  name: string;
  /** 0 to 1. */
  weight: number;
  must_have: boolean;
  /** 1 to 5, or null when there is not enough evidence to score the dimension. */
  level: number | null;
  confidence: number | null;
  source: string;
  rationales: Record<string, string>;
  notes: string[];
  must_have_gap: boolean;
  evidence: Evidence[];
};

export type Assessment = {
  status: "none" | "pending" | "running" | "done" | "failed";
  error: string | null;
  rubric_id: number | null;
  rubric_version: number | null;
  model: string | null;
  mode: string | null;
  started_at: string | null;
  finished_at: string | null;
  overall_fit: number | null;
  coverage: number | null;
  fit_adjusted: number | null;
  flags: Flag[];
  notes: string[];
  dimensions: Dimension[];
  evidence: Evidence[];
};

export type Explanation = {
  top_contributors: Array<{ key: string; name: string; level: number | null; weight: number; contribution?: number }>;
  separating_dimensions: Array<{ key: string; name: string; level: number | null; level_above: number | null }>;
  must_have_gaps: Flag[];
  contradicted_claims: Flag[];
  ownership_checks?: Flag[];
  coverage: number;
};

export type RankItem = {
  application_id: number;
  label: string;
  stage: string | null;
  rank: number;
  tier: string;
  fit_adjusted: number;
  coverage: number;
  /** The plausible range of the fit, [low, high], on the same 0 to 100 scale. */
  band: [number, number];
  tie_group: number | null;
  suggested: boolean;
  suggestion_reasons: string[];
  flags: Flag[];
  explanation: Explanation;
  /** How far the rank moves when the rubric weights are nudged. */
  stability?: { min_rank: number; max_rank: number; label: "stable" | "moderate" | "sensitive" };
};

export type Ranking = { candidates: RankItem[]; shortlist_target?: number };

export type Job = { id: number; title: string; status?: string };

export type Identity = { name: string; email: string; phone: string | null };

export type VerificationResult = {
  verifier: string;
  verdict: Verdict;
  reason: string;
  needs_network?: boolean;
  evidence?: Array<{ url: string; snippet?: string }>;
  checked_at?: string | null;
};

export type VerifiedClaim = {
  claim_id: string;
  kind: string;
  section: string;
  text: string;
  verdict: Verdict | null;
  results: VerificationResult[];
  /** The CV page the claim was read from, and whether its passage was located and checked. */
  page?: number | null;
  located?: boolean;
};

/** The CV text a claim was read from, with some text on each side (staff only, audited). */
export type CvPassage = {
  page: number | null;
  before: string;
  text: string;
  after: string;
};

export type VerificationData = {
  status: "none" | "pending" | "running" | "done" | "failed" | "skipped";
  mode: string | null;
  started_at: string | null;
  finished_at: string | null;
  error: string | null;
  counts: Partial<Record<"checks" | "supported" | "partly_supported" | "contradicted" | "unverifiable" | "externally_supported", number>>;
  claims: VerifiedClaim[];
  requests: Array<{
    at: string;
    verifier: string;
    domain: string;
    path: string;
    status: number | null;
    cached?: boolean;
    error?: string | null;
    elapsed_ms: number;
  }>;
};

export type CandidateBoard = BoardData;

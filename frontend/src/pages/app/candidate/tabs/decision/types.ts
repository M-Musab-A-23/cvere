// The shapes of the decision, offer and feedback responses. They mirror backend/app/decision_service.py
// and backend/app/offer_service.py.
import type { Recommendation } from "../../../interviews/shared/types";

export type Outcome = "offer" | "reject" | "hold";
export type DecisionStatus = "proposed" | "approved" | "returned" | "final";

export type DecisionRecord = {
  id: number;
  outcome: Outcome;
  reason: string;
  proposed_by: string;
  proposed_by_id?: number;
  proposed_at: string | null;
  status: DecisionStatus;
  against_panel: boolean;
  approved_by?: string | null;
  approved_at?: string | null;
  approval_note?: string | null;
};

export type PacketDimension = {
  key: string;
  name: string;
  must_have: boolean;
  cv_level: number | null;
  cv_confidence: number | null;
  interview: Array<{ scorecard_id: number; interviewer: string; level: number }>;
  interview_mean: number | null;
  disagree: boolean;
  combined_level: number | null;
  combined_source: string | null;
};

export type BriefLine = { text: string; refs?: Array<{ dimension?: string; claim?: string; scorecard?: number }>; kind?: string };

export type Packet = {
  application_id: number;
  label: string;
  stage: string;
  can_decide: boolean;
  min_reason?: number;
  weights: { interview: number; cv: number };
  cv_fit: number | null;
  combined_fit: number | null;
  panel_majority: "yes" | "no" | null;
  recommendations: Partial<Record<Recommendation | "total", number>>;
  dimensions: PacketDimension[];
  open_issues: Array<{ type: string; detail: string }>;
  brief: { strengths: BriefLine[]; concerns: BriefLine[] };
  decision: DecisionRecord | null;
  history: DecisionRecord[];
};

export type OfferStatus = "sent" | "accepted" | "declined" | "withdrawn" | "expired";

export type Offer = {
  id: number;
  job_title: string;
  start_date: string;
  response_deadline: string;
  status: OfferStatus;
  decline_reason?: string | null;
  withdrawn_by?: string | null;
  withdraw_reason?: string | null;
};

export type OfferData = {
  offer: Offer | null;
  can_send: boolean;
  defaults: { employment_type?: string; location?: string; response_days?: number };
};

export type OfferDetails = {
  start_date: string;
  employment_type: string;
  location: string;
  compensation_text: string;
  response_days: number;
};

export type SentMessage = { message: string; link: string };

export type FeedbackPoint = { dimension_key: string; name: string; text: string };
export type Feedback = { id: number; status: "draft" | "approved"; strengths: FeedbackPoint[]; development: FeedbackPoint[] };
export type FeedbackData = { feedback: Feedback | null; can_prepare: boolean };

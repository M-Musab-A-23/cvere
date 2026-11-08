// Shapes of the public API responses the website pages use. They mirror backend/app/routers/public.py.

export type PublicJobCard = {
  id: number;
  title: string;
  department: string | null;
  location: string | null;
  employment_type: string;
  closes_at: string | null;
  summary: string;
};

export type AssessmentCriterion = { name: string; description: string; must_have: boolean };

export type PublicJob = Omit<PublicJobCard, "summary"> & {
  description: string;
  published_at: string | null;
  assessment_criteria: AssessmentCriterion[];
  retention_days: number;
};

export type SubmittedApplication = { status_token: string; reference: string };

// The candidate status page (GET /api/public/applications/status/{token}).

export type Slot = { id: number; starts_at: string; ends_at: string };

export type Booking = { id: number; starts_at: string; ends_at: string; can_change: boolean };

export type StatusInterview = {
  invitation_id: number;
  stage: string;
  duration_minutes: number;
  reschedules_left: number;
  booking: Booking | null;
};

export type StatusOffer = {
  status: "sent" | "accepted" | "declined" | "expired" | "withdrawn";
  job_title: string;
  start_date: string;
  employment_type: string;
  location?: string | null;
  compensation_text?: string | null;
  response_deadline: string;
  responded_at: string | null;
  can_respond: boolean;
  letter_url?: string | null;
  decline_reasons: string[];
};

export type StatusFeedback = { strengths: string[]; development: string[] };

export type StatusReview = {
  status: "open" | "resolved" | null;
  can_request?: boolean;
  max_message?: number;
  requested_at?: string | null;
  outcome?: string | null;
  response?: string | null;
};

export type StatusRetention = {
  retention_days: number;
  removal_date: string | null;
  text: string;
  can_export: boolean;
  can_delete: boolean;
  delete_effect: "withdraw" | "anonymise";
};

export type ApplicationStatus = {
  job_title: string;
  submitted_at: string;
  stage_label: string;
  interviews: StatusInterview[];
  offer: StatusOffer | null;
  feedback: StatusFeedback | null;
  review: StatusReview | null;
  retention: StatusRetention | null;
};

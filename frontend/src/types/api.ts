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

// The staff dashboard (GET /api/dashboard). It mirrors backend/app/routers/dashboard.py. Candidates
// are identified by `label` (for example "CV-000012"); no row carries a name.

export type StageCounts = { applied: number; screened: number; shortlisted: number; rejected: number; later: number };

export type DashboardJob = {
  id: number;
  title: string;
  department: string | null;
  closes_at: string | null;
  days_until_closing: number | null;
  counts: StageCounts;
  total: number;
  suggested_undecided: number;
};

export type DashboardDecisionRow = {
  decision_id: number;
  application_id: number;
  label: string;
  job_id: number;
  job_title: string;
  outcome: string;
  status: string;
  proposed_by: string;
  proposed_at: string;
};

export type DashboardAttention = {
  offers_awaiting_approval?: Array<DashboardDecisionRow & { own: boolean }>;
  fairness_flags?: Array<{ job_id: number; job_title: string; flag_count: number; attributes: string[] }>;
  against_panel?: DashboardDecisionRow[];
  old_holds?: DashboardDecisionRow[];
  review_requests?: Array<{
    review_id: number;
    application_id: number;
    label: string;
    job_id: number;
    job_title: string;
    created_at: string;
    has_message: boolean;
  }>;
  rubrics: Array<{ rubric_id: number; version: number; job_id: number; job_title: string }>;
  flagged: Array<{ application_id: number; label: string; job_id: number; job_title: string; flags: string[] }>;
  failed_jobs: Array<{
    id: number;
    kind: string;
    target_id: number;
    application_id: number | null;
    job_id: number | null;
    error: string | null;
    failed_at?: string | null;
    attempts: number;
  }>;
  parse_failed: Array<{ application_id: number; label: string; job_id: number; job_title: string }>;
};

export type QueueKindCounts = { queued: number; running: number; done: number; failed: number; cancelled: number };

export type DashboardQueue = {
  counts: Record<string, number>;
  by_kind: Record<string, QueueKindCounts>;
  running: Array<{ id: number; kind: string; target_id?: number; lane?: string; elapsed_seconds: number }>;
  model: { busy: boolean; queued: number; running: { id: number; kind: string; elapsed_seconds: number } | null };
};

export type Dashboard = { jobs: DashboardJob[]; attention: DashboardAttention; queue: DashboardQueue };

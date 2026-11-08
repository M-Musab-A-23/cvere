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

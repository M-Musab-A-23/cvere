// The job as GET /api/jobs and GET /api/jobs/:id return it (backend/app/schemas.py JobOut).

export type JobStatus = "draft" | "open" | "closed";

export type Job = {
  id: number;
  title: string;
  description: string;
  department: string | null;
  location: string | null;
  employment_type: string;
  status: JobStatus;
  closes_at: string | null;
  created_at: string;
  published_at: string | null;
  application_count: number;
  shortlist_target: number;
};

export type JobPayload = {
  title: string;
  description: string;
  department: string | null;
  location: string | null;
  employment_type: string;
  closes_at: string | null;
  shortlist_target?: number;
};

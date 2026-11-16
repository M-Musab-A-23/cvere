import type { Job, JobPayload } from "./types";

export type JobFormValues = {
  title: string;
  department: string;
  location: string;
  employment_type: string;
  closes_at: string;
  description: string;
  shortlist_target: string;
};

export type JobFormErrors = Partial<Record<keyof JobFormValues, string>>;

export const SHORTLIST_TARGET_MIN = 1;
export const SHORTLIST_TARGET_MAX = 50;

/** The order the fields appear in, so the first invalid one can be focused. */
export const FIELD_ORDER: Array<keyof JobFormValues> = [
  "title",
  "department",
  "location",
  "employment_type",
  "closes_at",
  "shortlist_target",
  "description",
];

export function toFormValues(job?: Partial<Job> | null): JobFormValues {
  return {
    title: job?.title ?? "",
    department: job?.department ?? "",
    location: job?.location ?? "",
    employment_type: job?.employment_type ?? "full_time",
    closes_at: job?.closes_at ?? "",
    description: job?.description ?? "",
    shortlist_target: job?.shortlist_target != null ? String(job.shortlist_target) : "",
  };
}

/** Blank means "use the default", so it is left out of the payload. */
export function shortlistTargetProblem(raw: string | number | null | undefined): string | null {
  const text = String(raw ?? "").trim();
  if (!text) return null;
  const value = Number(text);
  if (!Number.isInteger(value) || value < SHORTLIST_TARGET_MIN || value > SHORTLIST_TARGET_MAX) {
    return `Enter a whole number from ${SHORTLIST_TARGET_MIN} to ${SHORTLIST_TARGET_MAX}.`;
  }
  return null;
}

/** Every field that cannot be sent as it is, with what to do about it. */
export function validateJob(values: JobFormValues): JobFormErrors {
  const errors: JobFormErrors = {};
  if (!values.title.trim()) errors.title = "Enter a job title.";
  if (!values.description.trim()) errors.description = "Enter a job description.";
  const target = shortlistTargetProblem(values.shortlist_target);
  if (target) errors.shortlist_target = target;
  return errors;
}

export function firstInvalid(errors: JobFormErrors): keyof JobFormValues | null {
  return FIELD_ORDER.find((field) => errors[field]) ?? null;
}

export function toPayload(values: JobFormValues): JobPayload {
  return {
    title: values.title.trim(),
    description: values.description.trim(),
    department: values.department.trim() || null,
    location: values.location.trim() || null,
    employment_type: values.employment_type,
    closes_at: values.closes_at || null,
    ...(values.shortlist_target.trim() ? { shortlist_target: Number(values.shortlist_target) } : {}),
  };
}

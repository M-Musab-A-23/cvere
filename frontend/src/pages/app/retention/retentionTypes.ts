// The shapes of GET /api/retention and GET /api/retention/preview.

export type Overview = {
  policy: { retention_days_after_close: number; text: string };
  next_sweep: { at: string | null; last_run_at: string | null; pending: "running" | "queued" | null };
  history: Array<{ id: number; at: string; actor: string; actor_email: string | null; dry_run: boolean; applications: number; files_deleted?: number | null }>;
  hired_to_archive: Array<{ application_id: number; reference: string; job_title: string }>;
};

export type PreviewItem = {
  application_id: number;
  reference: string;
  job_title: string;
  job_closed_at: string | null;
  stage: string;
  cv_file: boolean;
  offer_letters: number;
  personal_fields: string[];
  demographics: boolean;
};

export type Preview = {
  cutoff: string | null;
  applications: PreviewItem[];
  totals: { applications: number; cv_files: number; offer_letters: number; demographics: number; notes: number };
};

export const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

/** What the preview says a sweep now would remove, in one sentence. */
export function previewSummary(totals: Preview["totals"]): string {
  return `${plural(totals.applications, "application")}: ${plural(totals.cv_files, "CV file")}, ${plural(totals.offer_letters, "offer letter")}, ${plural(
    totals.demographics,
    "set"
  )} of self-ID answers and ${plural(totals.notes, "note")}.`;
}

/** What the confirmation says before a sweep runs. */
export function sweepWarning(due: number): string {
  return due === 0
    ? "The preview shows nothing due, so nothing will be removed."
    : `It will remove the personal data of ${plural(due, "application")} listed in the preview. This cannot be undone.`;
}

// The words shown for a rubric's status and for where its dimensions came from. The codes are what
// the server stores; only these labels reach the screen.
import type { Rubric } from "./rubricRows";

export const RUBRIC_STATUS_LABELS: Record<Rubric["status"], string> = {
  generating: "Generating",
  draft: "Draft",
  approved: "Approved",
  failed: "Failed",
};

/** llm: written by the local model from the job description. fallback: built from the posting by
 *  fixed rules when the model could not write one. manual: a person changed the dimensions. */
const SOURCES: Record<string, { label: string; hint: string }> = {
  llm: { label: "Suggested", hint: "Suggested by the local model from the job description" },
  fallback: { label: "Template", hint: "Built from the job posting by fixed rules, because the model could not suggest one" },
  manual: { label: "Edited", hint: "Changed by a person after it was suggested" },
};

export function rubricStatusLabel(status: string): string {
  return RUBRIC_STATUS_LABELS[status as Rubric["status"]] ?? "Unknown";
}

/** The label and its longer explanation, or null when the source is missing or not one we know. */
export function rubricSource(source: string | null | undefined): { label: string; hint: string } | null {
  return (source && SOURCES[source]) || null;
}

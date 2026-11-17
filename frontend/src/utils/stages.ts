// The pipeline stages of an application: the words shown for each and the badge tone. Every page
// that shows a stage reads it from here, so no raw stage code reaches the screen.
import type { BadgeTone } from "../components/ui/Badge";

export const STAGE_LABELS: Record<string, string> = {
  applied: "Applied",
  screened: "Screened",
  shortlisted: "Shortlisted",
  rejected: "Rejected",
  interview_scheduled: "Interview scheduled",
  interviewed: "Interviewed",
  decided: "Decided",
  decision_pending: "Offer pending approval",
  offered: "Offered",
  hired: "Hired",
  offer_declined: "Offer declined",
  on_hold: "On hold",
  withdrawn: "Withdrawn",
};

/** A stage is a status, not a verdict and not an action, so none of them is red: a rejection is
 *  neutral like the other closed stages. Red is kept for destructive buttons and real failures. */
export const STAGE_TONES: Record<string, BadgeTone> = {
  shortlisted: "accent",
  rejected: "neutral",
  interview_scheduled: "info",
  interviewed: "info",
  offered: "success",
  hired: "success",
};

/** The label of a stage; an unknown code is turned into words rather than shown as it is. */
export function stageLabel(stage: string): string {
  const known = STAGE_LABELS[stage];
  if (known) return known;
  const words = stage.replace(/[_-]+/g, " ").trim();
  return words.charAt(0).toUpperCase() + words.slice(1);
}

export function stageTone(stage: string): BadgeTone {
  return STAGE_TONES[stage] ?? "neutral";
}

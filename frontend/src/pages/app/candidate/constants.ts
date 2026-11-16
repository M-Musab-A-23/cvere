import type { BadgeTone } from "../../../components/ui/Badge";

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

/** A stage is a status, not a verdict on the evidence, so only a rejection is red. */
export const STAGE_TONES: Record<string, BadgeTone> = {
  shortlisted: "accent",
  rejected: "danger",
  interview_scheduled: "info",
  interviewed: "info",
  offered: "success",
  hired: "success",
};

export const ACTION_LABELS: Record<string, string> = {
  shortlist: "Shortlist",
  reject: "Reject",
  undo: "Undo shortlist",
  undo_reject: "Undo rejection",
};

export const MODE_LABELS: Record<string, string> = {
  holistic: "Holistic",
  checklist: "Checklist",
  hybrid: "Hybrid (checklist + evidence features)",
};

export type TabId =
  | "overview"
  | "assessment"
  | "verification"
  | "cv"
  | "interviews"
  | "decision"
  | "notes"
  | "timeline";

export type TabDef = { id: TabId; label: string };

export const STAFF_TABS: TabDef[] = [
  { id: "overview", label: "Overview" },
  { id: "assessment", label: "Assessment" },
  { id: "verification", label: "Verification" },
  { id: "cv", label: "CV" },
  { id: "interviews", label: "Interviews" },
  { id: "decision", label: "Decision" },
  { id: "notes", label: "Notes" },
  { id: "timeline", label: "Timeline" },
];

export const INTERVIEWER_TABS: TabDef[] = [
  { id: "assessment", label: "Assessment" },
  { id: "verification", label: "Verification" },
  { id: "interviews", label: "Interviews" },
  { id: "notes", label: "Notes" },
];

export function tabsFor(staff: boolean): TabDef[] {
  return staff ? STAFF_TABS : INTERVIEWER_TABS;
}

/** The tab named in ?tab=, or the first tab of the role when it is missing or not one of theirs. */
export function resolveTab(tabs: readonly TabDef[], requested: string | null): TabId {
  return tabs.find((t) => t.id === requested)?.id ?? tabs[0].id;
}

export const SHORTCUTS: ReadonlyArray<readonly [string, string]> = [
  ["j", "Next candidate in the ranking"],
  ["k", "Previous candidate in the ranking"],
  ["s", "Shortlist this candidate"],
  ["r", "Reject this candidate"],
  ["?", "Show or hide this list"],
];

/** The blinded reference shown instead of a name, for example CV-000012. */
export function labelFor(applicationId: number | string): string {
  return `CV-${String(applicationId).padStart(6, "0")}`;
}

import type { IconName } from "../../../../../components/ui/Icon";

/** The icon for each kind of timeline event. Exact actions first, then by prefix; anything else
 *  gets the generic activity icon. */
const EXACT: Record<string, IconName> = {
  application_created: "upload",
  identity_revealed: "eye",
  cv_viewed: "eye",
  stage_changed: "git-branch",
  candidate_shortlisted: "git-branch",
  candidate_rejected: "git-branch",
  shortlist_undone: "git-branch",
  rejection_undone: "git-branch",
  scorecard_lint_warning: "alert-triangle",
  candidate_exported_data: "download",
  candidate_deleted_application: "lock",
  application_anonymised: "lock",
};

const PREFIXES: Array<[string, IconName]> = [
  ["interview_kit", "book-open"],
  ["interview", "calendar"],
  ["scorecard", "check-circle"],
  ["verification", "shield-check"],
  ["assessment", "cpu"],
  ["cv_", "file-text"],
  ["note", "message"],
  ["decision", "scale"],
  ["offer", "mail"],
  ["feedback", "message"],
  ["review", "flag"],
];

export function timelineIcon(action: string): IconName {
  if (EXACT[action]) return EXACT[action];
  const match = PREFIXES.find(([prefix]) => action.startsWith(prefix));
  return match ? match[1] : "activity";
}

/** Identity reveals are always drawn so that they stand out. */
export function isIdentityReveal(action: string): boolean {
  return action === "identity_revealed";
}

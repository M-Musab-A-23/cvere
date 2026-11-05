export const OUTCOME_LABELS = { offer: "Make an offer", reject: "Reject", hold: "Put on hold" };
export const RECOMMENDATION_LABELS = {
  strong_yes: "Strong yes",
  yes: "Yes",
  no: "No",
  strong_no: "Strong no",
};
export const STATUS_LABELS = {
  proposed: "Waiting for approval",
  approved: "Approved",
  returned: "Returned",
  final: "Final",
};
export const MIN_REASON = 20;
export const MIN_NOTE = 10;

// An offer when most interviewers said no, or a rejection when most said yes. The server decides
// again; this is what the form warns about before anything is sent.
export function againstPanel(outcome, majority) {
  return (outcome === "offer" && majority === "no") || (outcome === "reject" && majority === "yes");
}

export function mentionsPanel(reason) {
  return /\b(panel|interviewers?)\b/i.test(reason || "");
}

export function level(value) {
  return value == null ? "–" : Number(value).toFixed(1).replace(/\.0$/, "");
}

export function reasonProblem(outcome, reason, majority) {
  if ((reason || "").trim().length < MIN_REASON) return `Write a reason of at least ${MIN_REASON} characters.`;
  if (againstPanel(outcome, majority) && !mentionsPanel(reason))
    return "The reason must say that this goes against the panel's recommendation (mention the panel or the interviewers).";
  return null;
}

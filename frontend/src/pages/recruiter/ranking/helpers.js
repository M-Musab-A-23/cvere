// Pure helpers for the ranking tab.

export const TIERS = {
  strong_match: "Strong match",
  possible_match: "Possible match",
  insufficient_evidence: "Insufficient evidence",
  unlikely_match: "Unlikely match",
};

export const STAGES = {
  screened: "Screened",
  shortlisted: "Shortlisted",
  interview_scheduled: "Interview scheduled",
  interviewed: "Interviewed",
  rejected: "Rejected",
};

export const MIN_REASON = 10;
export const COMPARE_MIN = 2;
export const COMPARE_MAX = 4;

// "tied [4–5]" for candidates in a tie group; the plain rank otherwise.
export function rankDisplay(item, items) {
  if (item.tie_group == null) return { tied: false, text: String(item.rank) };
  const ranks = items.filter((i) => i.tie_group === item.tie_group).map((i) => i.rank);
  return { tied: true, text: `[${Math.min(...ranks)}–${Math.max(...ranks)}]` };
}

export function hasFlag(item, type) {
  return (item.flags ?? []).some((f) => f.type === type);
}

export function applyFilters(items, { tier = "", stage = "", mustHaveGap = false, contradicted = false }) {
  return items.filter(
    (i) =>
      (!tier || i.tier === tier) &&
      (!stage || i.stage === stage) &&
      (!mustHaveGap || hasFlag(i, "must_have_gap")) &&
      (!contradicted || hasFlag(i, "contradicted_claim"))
  );
}

// A decision disagrees with the system when it shortlists someone who was not suggested or
// rejects someone who was. Those need a written reason.
export function disagreeingItems(items, decision) {
  if (decision === "shortlist") return items.filter((i) => !i.suggested);
  if (decision === "reject") return items.filter((i) => i.suggested);
  if (ALWAYS_NEEDS_REASON.includes(decision)) return items;
  return [];
}

export function canCompare(count) {
  return count >= COMPARE_MIN && count <= COMPARE_MAX;
}

// Which stage a decision needs the candidates to be in.
// Undoing a rejection always needs a written reason.
export const ALWAYS_NEEDS_REASON = ["undo_reject"];

export const REQUIRED_STAGE = { shortlist: "screened", reject: "screened", undo: "shortlisted",
  undo_reject: "rejected",
};

export function allowedFor(items, decision) {
  return items.length > 0 && items.every((i) => i.stage === REQUIRED_STAGE[decision]);
}

export function reasonProblem(reason) {
  const length = (reason ?? "").trim().length;
  return length >= MIN_REASON ? null : `Write at least ${MIN_REASON} characters (${length} so far).`;
}

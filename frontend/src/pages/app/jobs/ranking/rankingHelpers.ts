// Pure helpers for the Ranking tab.
import type { RankItem } from "../../candidate/types";
import type { Decision } from "../../board/types";

export const TIER_ORDER = ["strong_match", "possible_match", "insufficient_evidence", "unlikely_match"] as const;

export const TIERS: Record<string, string> = {
  strong_match: "Strong match",
  possible_match: "Possible match",
  insufficient_evidence: "Insufficient evidence",
  unlikely_match: "Unlikely match",
};

export const STAGES: Record<string, string> = {
  screened: "Screened",
  shortlisted: "Shortlisted",
  interview_scheduled: "Interview scheduled",
  interviewed: "Interviewed",
  rejected: "Rejected",
};

export const MIN_REASON = 10;
export const COMPARE_MIN = 2;
export const COMPARE_MAX = 4;

/** Undoing a rejection always needs a written reason. */
export const ALWAYS_NEEDS_REASON: Decision[] = ["undo_reject"];

/** Which stage a decision needs the candidates to be in. */
export const REQUIRED_STAGE: Record<Decision, string> = {
  shortlist: "screened",
  reject: "screened",
  undo: "shortlisted",
  undo_reject: "rejected",
};

export type Filters = { tier: string; stage: string; mustHaveGap: boolean; contradicted: boolean };
export const NO_FILTERS: Filters = { tier: "", stage: "", mustHaveGap: false, contradicted: false };

/** "tied [4–5]" for candidates in a tie group; the plain rank otherwise. */
export function rankDisplay(item: RankItem, items: readonly RankItem[]): { tied: boolean; text: string } {
  if (item.tie_group == null) return { tied: false, text: String(item.rank) };
  const ranks = items.filter((i) => i.tie_group === item.tie_group).map((i) => i.rank);
  return { tied: true, text: `[${Math.min(...ranks)}–${Math.max(...ranks)}]` };
}

export function hasFlag(item: Pick<RankItem, "flags">, type: string): boolean {
  return (item.flags ?? []).some((f) => f.type === type);
}

export function applyFilters(items: readonly RankItem[], { tier, stage, mustHaveGap, contradicted }: Filters): RankItem[] {
  return items.filter(
    (i) =>
      (!tier || i.tier === tier) &&
      (!stage || i.stage === stage) &&
      (!mustHaveGap || hasFlag(i, "must_have_gap")) &&
      (!contradicted || hasFlag(i, "contradicted_claim"))
  );
}

/** The ranked candidates by tier, in tier order, each group keeping the ranking order. A tier with
 *  nobody in it is left out. */
export function groupByTier(items: readonly RankItem[]): Array<{ tier: string; label: string; items: RankItem[] }> {
  const known = TIER_ORDER.map((tier) => ({ tier, label: TIERS[tier], items: items.filter((i) => i.tier === tier) }));
  const other = items.filter((i) => !TIER_ORDER.includes(i.tier as (typeof TIER_ORDER)[number]));
  const groups = other.length ? [...known, { tier: "other", label: "Other", items: other }] : known;
  return groups.filter((g) => g.items.length > 0);
}

/** A decision disagrees with the system when it shortlists someone who was not suggested or
 *  rejects someone who was. Those need a written reason. */
export function disagreeingItems(items: readonly RankItem[], decision: Decision): RankItem[] {
  if (decision === "shortlist") return items.filter((i) => !i.suggested);
  if (decision === "reject") return items.filter((i) => i.suggested);
  if (ALWAYS_NEEDS_REASON.includes(decision)) return [...items];
  return [];
}

export function canCompare(count: number): boolean {
  return count >= COMPARE_MIN && count <= COMPARE_MAX;
}

export function allowedFor(items: readonly RankItem[], decision: Decision): boolean {
  return items.length > 0 && items.every((i) => i.stage === REQUIRED_STAGE[decision]);
}

export function reasonProblem(reason: string | null | undefined): string | null {
  const length = (reason ?? "").trim().length;
  return length >= MIN_REASON ? null : `Write at least ${MIN_REASON} characters (${length} so far).`;
}

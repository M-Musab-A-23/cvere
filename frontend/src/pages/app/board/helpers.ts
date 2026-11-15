// Pure rules for the pipeline board. The moves come from the server (the same table the decision
// endpoints check), so the board never allows what the API would refuse.
import type { Card, Column, Move } from "./types";

export const FLAG_LABELS: Record<string, string> = {
  must_have_gap: "Must-have gap",
  ownership_check: "Ownership check",
  contradicted_claim: "Contradicted claim",
  rationale_flagged: "Rationale flagged",
};

export const FLAG_SHORT: Record<string, string> = {
  must_have_gap: "Gap",
  ownership_check: "Owner",
  contradicted_claim: "Conflict",
  rationale_flagged: "Check",
};

export const TIERS: Record<string, string> = {
  strong_match: "Strong match",
  possible_match: "Possible match",
  insufficient_evidence: "Insufficient evidence",
  unlikely_match: "Unlikely match",
};

/** The column a card sits in. */
export function columnOf(columns: readonly Column[], card: Pick<Card, "stage">): string | null {
  return columns.find((c) => c.stages.includes(card.stage))?.key ?? null;
}

/** The move that takes a card to a column, or undefined when the API has no such move. */
export function moveFor(moves: readonly Move[], card: Pick<Card, "stage">, targetKey: string): Move | undefined {
  return moves.find((m) => m.from === card.stage && m.to === targetKey);
}

/** A move disagrees with the suggestion when it shortlists someone who was not suggested or rejects
 *  someone who was. Those, and undoing a rejection, need a written reason. */
export function needsReason(move: Move, card: Pick<Card, "suggested">): boolean {
  if (move.always_needs_reason) return true;
  return (move.decision === "shortlist" && !card.suggested) || (move.decision === "reject" && card.suggested);
}

/** The columns a dragged card may be dropped in. */
export function validTargets(moves: readonly Move[], columns: readonly Column[], card: Pick<Card, "stage">): string[] {
  return columns.filter((c) => !c.disabled && c.droppable !== false && moveFor(moves, card, c.key)).map((c) => c.key);
}

export type Filters = { tier: string; flag: string; suggestedOnly: boolean; search: string };

export const NO_FILTERS: Filters = { tier: "", flag: "", suggestedOnly: false, search: "" };

/** Narrows the cards. The search matches the candidate code or the text of a gap, ignoring case. */
export function applyFilters(cards: readonly Card[], { tier, flag, suggestedOnly, search }: Filters): Card[] {
  const needle = (search ?? "").trim().toLowerCase();
  return cards.filter(
    (c) =>
      (!tier || c.tier === tier) &&
      (!flag || c.flags.includes(flag)) &&
      (!suggestedOnly || c.suggested) &&
      (!needle || c.label.toLowerCase().includes(needle) || (c.gaps ?? []).some((g) => g.toLowerCase().includes(needle)))
  );
}

export function filtersActive(filters: Filters): boolean {
  return (Object.keys(NO_FILTERS) as Array<keyof Filters>).some((key) => filters[key] !== NO_FILTERS[key]);
}

/** Cards of one column, best first: ranked cards by rank, then the rest by id. */
export function sortCards(cards: readonly Card[]): Card[] {
  return [...cards].sort((a, b) => {
    const ra = a.rank ?? Infinity;
    const rb = b.rank ?? Infinity;
    return ra === rb ? a.application_id - b.application_id : ra - rb;
  });
}

export function setStage(cards: readonly Card[], applicationId: number, stage: string): Card[] {
  return cards.map((c) => (c.application_id === applicationId ? { ...c, stage } : c));
}

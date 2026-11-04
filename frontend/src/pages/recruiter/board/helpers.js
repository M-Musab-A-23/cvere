// Pure rules for the pipeline board. The moves come from the server (the same table the decision
// endpoints check), so the board never allows what the API would refuse.

export const FLAG_LABELS = {
  must_have_gap: "Must-have gap",
  ownership_check: "Ownership check",
  contradicted_claim: "Contradicted claim",
  rationale_flagged: "Rationale flagged",
};

export const FLAG_SHORT = {
  must_have_gap: "Gap",
  ownership_check: "Owner",
  contradicted_claim: "Conflict",
  rationale_flagged: "Check",
};

// The column a card sits in.
export function columnOf(columns, card) {
  return columns.find((c) => c.stages.includes(card.stage))?.key ?? null;
}

// The move that takes a card to a column, or undefined when the API has no such move.
export function moveFor(moves, card, targetKey) {
  return moves.find((m) => m.from === card.stage && m.to === targetKey);
}

// A move disagrees with the suggestion when it shortlists someone who was not suggested or rejects
// someone who was. Those, and undoing a rejection, need a written reason.
export function needsReason(move, card) {
  if (move.always_needs_reason) return true;
  return (move.decision === "shortlist" && !card.suggested) || (move.decision === "reject" && card.suggested);
}

// The columns a dragged card may be dropped in.
export function validTargets(moves, columns, card) {
  return columns.filter((c) => !c.disabled && moveFor(moves, card, c.key)).map((c) => c.key);
}

export const NO_FILTERS = { tier: "", flag: "", suggestedOnly: false, search: "" };

export function applyFilters(cards, { tier, flag, suggestedOnly, search }) {
  const needle = (search ?? "").trim().toLowerCase();
  return cards.filter(
    (c) =>
      (!tier || c.tier === tier) &&
      (!flag || c.flags.includes(flag)) &&
      (!suggestedOnly || c.suggested) &&
      (!needle || c.label.toLowerCase().includes(needle))
  );
}

export function filtersActive(filters) {
  return Object.keys(NO_FILTERS).some((key) => filters[key] !== NO_FILTERS[key]);
}

// Cards of one column, best first: ranked cards by rank, then the rest by id.
export function sortCards(cards) {
  return [...cards].sort((a, b) => {
    const ra = a.rank ?? Infinity;
    const rb = b.rank ?? Infinity;
    return ra === rb ? a.application_id - b.application_id : ra - rb;
  });
}

export function setStage(cards, applicationId, stage) {
  return cards.map((c) => (c.application_id === applicationId ? { ...c, stage } : c));
}

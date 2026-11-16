import type { SavedScorecard, ScorecardDimension, ScorecardDraft } from "./types";

export function emptyScorecard(dimensions: readonly ScorecardDimension[]): ScorecardDraft {
  return {
    ratings: Object.fromEntries(dimensions.map((d) => [d.key, { level: null, not_assessed: false, notes: "" }])),
    recommendation: null,
    summary: "",
  };
}

export function fromSaved(saved: SavedScorecard | null | undefined, dimensions: readonly ScorecardDimension[]): ScorecardDraft {
  const empty = emptyScorecard(dimensions);
  if (!saved) return empty;
  return {
    ratings: { ...empty.ratings, ...saved.ratings },
    recommendation: saved.recommendation ?? null,
    summary: saved.summary ?? "",
  };
}

/** What still stops a submission; the server checks the same. */
export function missing(card: ScorecardDraft, dimensions: readonly ScorecardDimension[]): string[] {
  const out = dimensions
    .filter((d) => card.ratings[d.key]?.level == null && !card.ratings[d.key]?.not_assessed)
    .map((d) => d.name);
  if (!card.recommendation) out.push("the overall recommendation");
  return out;
}

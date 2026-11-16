import type { Assessment, Dimension, RankItem } from "./types";

export type Contributor = { key: string; name: string; level: number; weight: number };

/** The dimensions that carry the score most: the ranking explanation when the candidate is ranked,
 *  otherwise the scored dimensions by weight times level. */
export function topContributors(result: Pick<Assessment, "dimensions">, rankItem: RankItem | undefined, count = 3): Contributor[] {
  const fromRanking = rankItem?.explanation?.top_contributors;
  if (fromRanking && fromRanking.length > 0) {
    return fromRanking
      .filter((c): c is typeof c & { level: number } => c.level != null)
      .slice(0, count)
      .map((c) => ({ key: c.key, name: c.name, level: c.level, weight: c.weight }));
  }
  return result.dimensions
    .filter((d): d is Dimension & { level: number } => d.level != null)
    .sort((a, b) => b.weight * b.level - a.weight * a.level || a.dimension_key.localeCompare(b.dimension_key))
    .slice(0, count)
    .map((d) => ({ key: d.dimension_key, name: d.name, level: d.level, weight: d.weight }));
}

export type Gap = { key: string; name: string; kind: "must_have" | "insufficient" };

/** The dimensions without enough evidence. A must-have among them is a gap a person should look at;
 *  any other is only unscored, which is not the same as scored low. */
export function gaps(result: Pick<Assessment, "dimensions">): Gap[] {
  return result.dimensions
    .filter((d) => d.level == null || d.must_have_gap)
    .map((d) => ({ key: d.dimension_key, name: d.name, kind: d.must_have_gap ? ("must_have" as const) : ("insufficient" as const) }));
}

import { describe, expect, it } from "vitest";
import { gaps, topContributors } from "./overview";
import type { Dimension, RankItem } from "./types";

const dim = (key: string, level: number | null, weight: number, extra: Partial<Dimension> = {}): Dimension => ({
  dimension_key: key,
  name: key.toUpperCase(),
  weight,
  must_have: false,
  level,
  confidence: null,
  source: "llm",
  rationales: {},
  notes: [],
  must_have_gap: false,
  evidence: [],
  ...extra,
});

describe("topContributors", () => {
  const dimensions = [dim("a", 2, 0.5), dim("b", 5, 0.3), dim("c", null, 0.1), dim("d", 4, 0.1), dim("e", 3, 0.1)];

  it("orders the scored dimensions by weight times level and skips unscored ones", () => {
    expect(topContributors({ dimensions }, undefined).map((c) => c.key)).toEqual(["b", "a", "d"]);
  });

  it("uses the ranking explanation when the candidate is ranked", () => {
    const rank = {
      explanation: {
        top_contributors: [
          { key: "x", name: "X", level: 5, weight: 0.4 },
          { key: "y", name: "Y", level: null, weight: 0.2 },
        ],
      },
    } as unknown as RankItem;
    expect(topContributors({ dimensions }, rank)).toEqual([{ key: "x", name: "X", level: 5, weight: 0.4 }]);
  });

  it("falls back to the dimensions when the explanation has none", () => {
    const rank = { explanation: { top_contributors: [] } } as unknown as RankItem;
    expect(topContributors({ dimensions }, rank, 1).map((c) => c.key)).toEqual(["b"]);
  });

  it("is empty when no dimension has a level", () => {
    expect(topContributors({ dimensions: [dim("a", null, 1)] }, undefined)).toEqual([]);
  });
});

describe("gaps", () => {
  it("marks a must-have without evidence and calls any other unscored dimension insufficient evidence", () => {
    const list = gaps({
      dimensions: [dim("a", 3, 0.5), dim("b", null, 0.3, { must_have: true, must_have_gap: true }), dim("c", null, 0.2)],
    });
    expect(list).toEqual([
      { key: "b", name: "B", kind: "must_have" },
      { key: "c", name: "C", kind: "insufficient" },
    ]);
  });

  it("is empty when every dimension has a level", () => {
    expect(gaps({ dimensions: [dim("a", 1, 1)] })).toEqual([]);
  });
});

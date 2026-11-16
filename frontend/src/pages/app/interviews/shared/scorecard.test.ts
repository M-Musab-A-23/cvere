import { describe, expect, it } from "vitest";
import { emptyScorecard, fromSaved, missing } from "./scorecard";

const DIMS = [
  { key: "backend", name: "Backend", anchors: [{ level: 1, description: "Basic" }] },
  { key: "teamwork", name: "Teamwork", anchors: [{ level: 1, description: "Basic" }] },
];

describe("scorecard", () => {
  it("starts empty with a rating per dimension", () => {
    const card = emptyScorecard(DIMS);
    expect(Object.keys(card.ratings)).toEqual(["backend", "teamwork"]);
    expect(card.recommendation).toBeNull();
  });

  it("lists every dimension and the recommendation that still stop a submission", () => {
    expect(missing(emptyScorecard(DIMS), DIMS)).toEqual(["Backend", "Teamwork", "the overall recommendation"]);
  });

  it("counts a dimension marked not assessed as answered", () => {
    const card = emptyScorecard(DIMS);
    card.ratings.backend = { level: 3, not_assessed: false, notes: "" };
    card.ratings.teamwork = { level: null, not_assessed: true, notes: "" };
    card.recommendation = "yes";
    expect(missing(card, DIMS)).toEqual([]);
  });

  it("fills a saved draft over the empty one", () => {
    const card = fromSaved({ ratings: { backend: { level: 4, not_assessed: false, notes: "Solid" } }, recommendation: "yes" }, DIMS);
    expect(card.ratings.backend.level).toBe(4);
    expect(card.ratings.teamwork.level).toBeNull();
    expect(card.summary).toBe("");
  });
});

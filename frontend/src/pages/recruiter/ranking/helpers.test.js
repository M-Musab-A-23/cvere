import { describe, expect, it } from "vitest";
import {
  allowedFor,
  applyFilters,
  canCompare,
  disagreeingItems,
  rankDisplay,
  reasonProblem,
} from "./helpers.js";

const item = (id, extra = {}) => ({
  application_id: id,
  rank: id,
  tie_group: null,
  tier: "possible_match",
  stage: "screened",
  suggested: false,
  flags: [],
  ...extra,
});

describe("rankDisplay", () => {
  it("shows the plain rank for a candidate who is not tied", () => {
    expect(rankDisplay(item(3), [item(3)])).toEqual({ tied: false, text: "3" });
  });

  it("shows the whole range for every member of a tie group", () => {
    const items = [item(1), item(2, { tie_group: 1 }), item(3, { tie_group: 1 }), item(4)];
    expect(rankDisplay(items[1], items)).toEqual({ tied: true, text: "[2–3]" });
    expect(rankDisplay(items[2], items)).toEqual({ tied: true, text: "[2–3]" });
  });
});

describe("applyFilters", () => {
  const items = [
    item(1, { tier: "strong_match", stage: "shortlisted" }),
    item(2, { flags: [{ type: "must_have_gap" }] }),
    item(3, { flags: [{ type: "contradicted_claim" }, { type: "must_have_gap" }] }),
  ];
  it("keeps the ranking order and combines filters", () => {
    expect(applyFilters(items, {}).map((i) => i.rank)).toEqual([1, 2, 3]);
    expect(applyFilters(items, { tier: "strong_match" }).map((i) => i.rank)).toEqual([1]);
    expect(applyFilters(items, { stage: "screened" }).map((i) => i.rank)).toEqual([2, 3]);
    expect(applyFilters(items, { mustHaveGap: true }).map((i) => i.rank)).toEqual([2, 3]);
    expect(applyFilters(items, { mustHaveGap: true, contradicted: true }).map((i) => i.rank)).toEqual([3]);
  });
});

describe("disagreeingItems", () => {
  const items = [item(1, { suggested: true }), item(2, { suggested: false })];
  it("flags shortlisting the not-suggested and rejecting the suggested", () => {
    expect(disagreeingItems(items, "shortlist").map((i) => i.rank)).toEqual([2]);
    expect(disagreeingItems(items, "reject").map((i) => i.rank)).toEqual([1]);
    expect(disagreeingItems(items, "undo")).toEqual([]);
  });
  it("always asks for a reason when a rejection is undone", () => {
    expect(disagreeingItems(items, "undo_reject").map((i) => i.rank)).toEqual([1, 2]);
  });
});

describe("canCompare", () => {
  it("needs two to four selections", () => {
    expect([0, 1, 2, 3, 4, 5].map(canCompare)).toEqual([false, false, true, true, true, false]);
  });
});

describe("allowedFor", () => {
  it("needs every selected candidate in the stage the decision starts from", () => {
    const screened = item(1);
    const shortlisted = item(2, { stage: "shortlisted" });
    expect(allowedFor([screened], "shortlist")).toBe(true);
    expect(allowedFor([screened, shortlisted], "shortlist")).toBe(false);
    expect(allowedFor([shortlisted], "undo")).toBe(true);
    expect(allowedFor([item(5, { stage: "rejected" })], "undo_reject")).toBe(true);
    expect(allowedFor([shortlisted], "undo_reject")).toBe(false);
    expect(allowedFor([shortlisted], "reject")).toBe(false);
    expect(allowedFor([], "shortlist")).toBe(false);
  });
});

describe("reasonProblem", () => {
  it("asks for at least ten characters once trimmed", () => {
    expect(reasonProblem("short")).toMatch(/at least 10/);
    expect(reasonProblem("          ")).toMatch(/0 so far/);
    expect(reasonProblem("a long enough reason")).toBeNull();
  });
});

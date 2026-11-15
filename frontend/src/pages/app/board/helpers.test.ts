import { describe, expect, it } from "vitest";
import { ALL_STAGES, CARDS, COLUMNS, MOVES, card } from "./testData";
import {
  NO_FILTERS,
  applyFilters,
  columnOf,
  filtersActive,
  moveFor,
  needsReason,
  setStage,
  sortCards,
  validTargets,
} from "./helpers";

// The only moves the server allows (shortlist_service.TRANSITIONS), written out by hand so a wrong
// table in the response shows up here.
const SERVER_RULES: Record<string, string[]> = {
  screened: ["shortlisted", "rejected"],
  shortlisted: ["screened"],
  rejected: ["screened"],
};

describe("moveFor and validTargets", () => {
  it("allows exactly the moves the server lists, for every stage and every column", () => {
    for (const stage of ALL_STAGES) {
      const allowed = COLUMNS.filter((c) => moveFor(MOVES, { stage }, c.key)).map((c) => c.key);
      expect(allowed, `from ${stage}`).toEqual(
        COLUMNS.map((c) => c.key).filter((key) => (SERVER_RULES[stage] ?? []).includes(key))
      );
    }
  });

  it("names the decision of each move", () => {
    expect(moveFor(MOVES, card(1), "shortlisted")?.decision).toBe("shortlist");
    expect(moveFor(MOVES, card(1), "rejected")?.decision).toBe("reject");
    expect(moveFor(MOVES, card(3, { stage: "shortlisted" }), "screened")?.decision).toBe("undo");
    expect(moveFor(MOVES, card(4, { stage: "rejected" }), "screened")?.decision).toBe("undo_reject");
  });

  it("refuses a move the table does not list", () => {
    expect(moveFor(MOVES, card(1), "applied")).toBeUndefined();
    expect(moveFor(MOVES, card(3, { stage: "shortlisted" }), "rejected")).toBeUndefined();
    expect(moveFor(MOVES, card(4, { stage: "rejected" }), "shortlisted")).toBeUndefined();
  });

  it("lists the columns a card may be dropped in, never Interview or Decision", () => {
    expect(validTargets(MOVES, COLUMNS, card(1))).toEqual(["shortlisted", "rejected"]);
    expect(validTargets(MOVES, COLUMNS, card(5, { stage: "applied" }))).toEqual([]);
    for (const stage of ALL_STAGES) {
      const targets = validTargets(MOVES, COLUMNS, { stage });
      expect(targets).not.toContain("interview");
      expect(targets).not.toContain("decision");
    }
  });

  it("never lists a column marked not droppable, even if a move pointed at it", () => {
    const odd = [...MOVES, { decision: "shortlist" as const, from: "screened", to: "interview", always_needs_reason: false }];
    expect(validTargets(odd, COLUMNS, card(1))).toEqual(["shortlisted", "rejected"]);
  });

  it("finds the column of a stage, or null for an unknown stage", () => {
    expect(columnOf(COLUMNS, { stage: "interviewed" })).toBe("interview");
    expect(columnOf(COLUMNS, { stage: "on_hold" })).toBe("decision");
    expect(columnOf(COLUMNS, { stage: "mystery" })).toBeNull();
  });
});

describe("needsReason", () => {
  it("asks when a move disagrees with the suggestion, and always for undoing a rejection", () => {
    const [shortlist, reject, , undoReject] = MOVES;
    expect(needsReason(shortlist, card(1, { suggested: true }))).toBe(false);
    expect(needsReason(shortlist, card(1, { suggested: false }))).toBe(true);
    expect(needsReason(reject, card(1, { suggested: true }))).toBe(true);
    expect(needsReason(reject, card(1, { suggested: false }))).toBe(false);
    expect(needsReason(undoReject, card(4, { stage: "rejected" }))).toBe(true);
  });

  it("does not ask to undo a shortlist", () => {
    expect(needsReason(MOVES[2], card(3, { stage: "shortlisted", suggested: true }))).toBe(false);
    expect(needsReason(MOVES[2], card(3, { stage: "shortlisted", suggested: false }))).toBe(false);
  });
});

describe("applyFilters", () => {
  const ids = (filters: Partial<typeof NO_FILTERS>) =>
    applyFilters(CARDS, { ...NO_FILTERS, ...filters }).map((c) => c.application_id);

  it("returns every card with no filter", () => {
    expect(ids({})).toEqual([1, 2, 3, 4, 5]);
  });

  it("filters by tier, flag and suggestion", () => {
    expect(ids({ tier: "strong_match" })).toEqual([1, 3]);
    expect(ids({ flag: "must_have_gap" })).toEqual([4]);
    expect(ids({ suggestedOnly: true })).toEqual([1, 3]);
  });

  it("searches the candidate code, ignoring case and spaces around it", () => {
    expect(ids({ search: "cv-000002" })).toEqual([2]);
    expect(ids({ search: "  000002 " })).toEqual([2]);
    expect(ids({ search: "nothing" })).toEqual([]);
  });

  it("searches the text of a gap", () => {
    expect(ids({ search: "python" })).toEqual([4]);
  });

  it("combines filters", () => {
    expect(ids({ tier: "strong_match", search: "3" })).toEqual([3]);
  });

  it("reports whether any filter is on", () => {
    expect(filtersActive(NO_FILTERS)).toBe(false);
    expect(filtersActive({ ...NO_FILTERS, search: "x" })).toBe(true);
    expect(filtersActive({ ...NO_FILTERS, suggestedOnly: true })).toBe(true);
  });
});

describe("sortCards and setStage", () => {
  it("puts ranked cards first by rank, then the rest by id", () => {
    const cards = [card(9, { rank: null }), card(2, { rank: 3 }), card(7, { rank: 1 }), card(4, { rank: null })];
    expect(sortCards(cards).map((c) => c.application_id)).toEqual([7, 2, 4, 9]);
  });

  it("does not change the list it sorts", () => {
    const cards = [card(2, { rank: 2 }), card(1, { rank: 1 })];
    sortCards(cards);
    expect(cards.map((c) => c.application_id)).toEqual([2, 1]);
  });

  it("changes the stage of one card and leaves the rest", () => {
    const next = setStage(CARDS, 1, "shortlisted");
    expect(next.find((c) => c.application_id === 1)?.stage).toBe("shortlisted");
    expect(next.filter((c) => c.application_id !== 1)).toEqual(CARDS.filter((c) => c.application_id !== 1));
    expect(CARDS[0].stage).toBe("screened");
  });
});

import { describe, expect, it } from "vitest";
import { laneStateFor } from "./laneState";
import { COLUMNS, MOVES } from "./testData";

const lane = (key: string) => COLUMNS.find((c) => c.key === key)!;

// Every source stage against every lane. Only the four moves in the table are allowed.
const CASES: Array<[string, string, "source" | "allowed" | "blocked"]> = [
  ["applied", "applied", "source"],
  ["applied", "screened", "blocked"],
  ["applied", "shortlisted", "blocked"],
  ["applied", "rejected", "blocked"],
  ["applied", "interview", "blocked"],
  ["applied", "decision", "blocked"],
  ["screened", "applied", "blocked"],
  ["screened", "screened", "source"],
  ["screened", "shortlisted", "allowed"],
  ["screened", "rejected", "allowed"],
  ["screened", "interview", "blocked"],
  ["screened", "decision", "blocked"],
  ["shortlisted", "applied", "blocked"],
  ["shortlisted", "screened", "allowed"],
  ["shortlisted", "shortlisted", "source"],
  ["shortlisted", "rejected", "blocked"],
  ["shortlisted", "interview", "blocked"],
  ["shortlisted", "decision", "blocked"],
  ["rejected", "applied", "blocked"],
  ["rejected", "screened", "allowed"],
  ["rejected", "shortlisted", "blocked"],
  ["rejected", "rejected", "source"],
  ["rejected", "interview", "blocked"],
  ["rejected", "decision", "blocked"],
  ["interview_scheduled", "interview", "source"],
  ["interview_scheduled", "screened", "blocked"],
  ["decision_pending", "decision", "source"],
  ["decision_pending", "rejected", "blocked"],
];

describe("laneStateFor", () => {
  it.each(CASES)("a card in %s over %s is %s", (stage, key, expected) => {
    expect(laneStateFor({ stage }, lane(key), MOVES, false)).toBe(expected);
  });

  it("is active when an allowed lane is under the pointer", () => {
    expect(laneStateFor({ stage: "shortlisted" }, lane("screened"), MOVES, true)).toBe("active");
  });

  it("stays blocked and source under the pointer", () => {
    expect(laneStateFor({ stage: "shortlisted" }, lane("rejected"), MOVES, true)).toBe("blocked");
    expect(laneStateFor({ stage: "shortlisted" }, lane("shortlisted"), MOVES, true)).toBe("source");
  });

  it("is idle when nothing is dragged", () => {
    expect(laneStateFor(null, lane("screened"), MOVES, false)).toBe("idle");
  });

  it("never allows a lane the server marks as not droppable, even with a move to it", () => {
    const moves = [...MOVES, { decision: "shortlist" as const, from: "screened", to: "interview", always_needs_reason: false }];
    expect(laneStateFor({ stage: "screened" }, lane("interview"), moves, true)).toBe("blocked");
  });
});

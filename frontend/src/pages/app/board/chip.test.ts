import { describe, expect, it } from "vitest";
import { chipFor } from "./chip";
import { COLUMNS, MOVES } from "./testData";

const shortlisted = { stage: "shortlisted" };

describe("chipFor", () => {
  it("is empty over no lane", () => {
    expect(chipFor(shortlisted, null, COLUMNS, MOVES)).toEqual({ kind: "none" });
  });

  it("names both lanes over an allowed lane", () => {
    expect(chipFor(shortlisted, "screened", COLUMNS, MOVES)).toEqual({ kind: "allowed", from: "Shortlisted", to: "Screened" });
  });

  it("names the lane over a blocked one, for a lane with no move and for Interview", () => {
    expect(chipFor(shortlisted, "rejected", COLUMNS, MOVES)).toEqual({ kind: "blocked", to: "Rejected" });
    expect(chipFor(shortlisted, "applied", COLUMNS, MOVES)).toEqual({ kind: "blocked", to: "Applied" });
    expect(chipFor(shortlisted, "interview", COLUMNS, MOVES)).toEqual({ kind: "blocked", to: "Interview" });
  });

  it("is empty over the lane the card came from", () => {
    expect(chipFor(shortlisted, "shortlisted", COLUMNS, MOVES)).toEqual({ kind: "none" });
  });

  it("is empty for a lane that does not exist", () => {
    expect(chipFor(shortlisted, "gone", COLUMNS, MOVES)).toEqual({ kind: "none" });
  });
});

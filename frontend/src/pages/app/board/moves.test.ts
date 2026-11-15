import { describe, expect, it } from "vitest";
import { ALL_STAGES, COLUMNS, MOVES, card } from "./testData";
import { allowedLanes, askForReason, isDroppable, laneChoices, reasonPrompt, undoFor } from "./moves";

describe("isDroppable", () => {
  it("is false for Interview and Decision and true for the other lanes", () => {
    expect(COLUMNS.filter((c) => !isDroppable(c)).map((c) => c.key)).toEqual(["interview", "decision"]);
  });

  it("is false for a disabled lane, and true when the server does not say", () => {
    expect(isDroppable({ ...COLUMNS[1], disabled: true })).toBe(false);
    expect(isDroppable({ ...COLUMNS[1], droppable: undefined })).toBe(true);
  });
});

describe("laneChoices", () => {
  it("lists the four droppable lanes, in the server's order, for every stage", () => {
    for (const stage of ALL_STAGES) {
      expect(laneChoices({ stage }, COLUMNS, MOVES).map((c) => c.key)).toEqual(["applied", "screened", "shortlisted", "rejected"]);
    }
  });

  it("allows shortlisted and rejected from screened, and marks the lane the card is in", () => {
    const choices = laneChoices(card(1), COLUMNS, MOVES);
    expect(choices.map((c) => [c.key, c.allowed, c.current])).toEqual([
      ["applied", false, false],
      ["screened", false, true],
      ["shortlisted", true, false],
      ["rejected", true, false],
    ]);
    expect(choices[2].move?.decision).toBe("shortlist");
  });

  it("allows only screened from shortlisted and from rejected", () => {
    expect(allowedLanes({ stage: "shortlisted" }, COLUMNS, MOVES)).toEqual(["screened"]);
    expect(allowedLanes({ stage: "rejected" }, COLUMNS, MOVES)).toEqual(["screened"]);
  });

  it("allows nothing from applied, Interview or Decision stages", () => {
    for (const stage of ["applied", "interview_scheduled", "interviewed", "decision_pending", "offered", "hired", "offer_declined", "on_hold"]) {
      expect(allowedLanes({ stage }, COLUMNS, MOVES), stage).toEqual([]);
    }
  });

  it("follows a different table from the server", () => {
    const table = [{ decision: "shortlist" as const, from: "applied", to: "screened", always_needs_reason: false }];
    expect(allowedLanes({ stage: "applied" }, COLUMNS, table)).toEqual(["screened"]);
    expect(allowedLanes({ stage: "screened" }, COLUMNS, table)).toEqual([]);
  });
});

describe("askForReason", () => {
  it("always asks when rejecting, and when reopening a rejection", () => {
    const [shortlist, reject, undo, undoReject] = MOVES;
    expect(askForReason(reject, card(1, { suggested: false }))).toBe(true);
    expect(askForReason(reject, card(1, { suggested: true }))).toBe(true);
    expect(askForReason(undoReject, card(4, { stage: "rejected" }))).toBe(true);
    expect(askForReason(undo, card(3, { stage: "shortlisted" }))).toBe(false);
    expect(askForReason(shortlist, card(1, { suggested: true }))).toBe(false);
  });

  it("asks to shortlist only a candidate the system did not suggest", () => {
    expect(askForReason(MOVES[0], card(2, { suggested: false }))).toBe(true);
  });
});

describe("undoFor", () => {
  it("takes a shortlist back with undo and a rejection back with undo_reject", () => {
    expect(undoFor(MOVES, MOVES[0])?.decision).toBe("undo");
    expect(undoFor(MOVES, MOVES[1])?.decision).toBe("undo_reject");
  });

  it("offers no undo of an undo", () => {
    expect(undoFor(MOVES, MOVES[2])).toBeUndefined();
    expect(undoFor(MOVES, MOVES[3])).toBeUndefined();
  });

  it("offers none when the server table has no matching undo", () => {
    expect(undoFor([MOVES[0]], MOVES[0])).toBeUndefined();
  });
});

describe("reasonPrompt", () => {
  it("warns when rejecting a candidate the system suggested", () => {
    const prompt = reasonPrompt(MOVES[1], card(1, { suggested: true }));
    expect(prompt.title).toBe("Reject CV-000001");
    expect(prompt.warning?.body).toMatch(/suggested shortlisting CV-000001/);
  });

  it("has no warning when rejecting a candidate the system did not suggest, but still asks", () => {
    const prompt = reasonPrompt(MOVES[1], card(2, { suggested: false }));
    expect(prompt.warning).toBeUndefined();
    expect(prompt.confirmLabel).toBe("Reject");
  });

  it("explains that shortlisting against the suggestion needs a reason", () => {
    expect(reasonPrompt(MOVES[0], card(2)).warning?.body).toMatch(/did not suggest CV-000002/);
  });

  it("explains that reopening a rejection needs a reason", () => {
    const prompt = reasonPrompt(MOVES[3], card(4, { stage: "rejected" }));
    expect(prompt.title).toBe("Reopen CV-000004");
    expect(prompt.warning?.title).toBe("Reopening needs a reason");
  });
});

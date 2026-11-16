import { describe, expect, it } from "vitest";
import { againstPanel, level, mentionsPanel, nextStep, reasonProblem } from "./helpers";

describe("decision helpers", () => {
  it("knows when a decision goes against the panel", () => {
    expect(againstPanel("offer", "no")).toBe(true);
    expect(againstPanel("reject", "yes")).toBe(true);
    expect(againstPanel("offer", "yes")).toBe(false);
    expect(againstPanel("reject", "no")).toBe(false);
    expect(againstPanel("hold", "no")).toBe(false);
    expect(againstPanel("offer", null)).toBe(false);
  });

  it("asks for twenty characters, and for the panel to be mentioned when going against it", () => {
    expect(reasonProblem("hold", "too short", null)).toMatch(/at least 20/);
    expect(reasonProblem("hold", "Waiting for the budget to be confirmed.", null)).toBeNull();
    expect(reasonProblem("offer", "Strong portfolio and a great take-home.", "no")).toMatch(/panel/);
    expect(reasonProblem("offer", "Against the panel: the take-home was excellent.", "no")).toBeNull();
    expect(mentionsPanel("The interviewers were split")).toBe(true);
  });

  it("formats a level", () => {
    expect(level(null)).toBe("–");
    expect(level(4)).toBe("4");
    expect(level(3.5)).toBe("3.5");
  });

  it("says what the next step is for every stage", () => {
    const base = { can_decide: false, decision: null };
    expect(nextStep({ ...base, stage: "interviewed", can_decide: true })).toMatch(/Record a decision/);
    expect(nextStep({ ...base, stage: "interview_scheduled" })).toMatch(/Finish the interviews/);
    expect(
      nextStep({
        ...base,
        stage: "decision_pending",
        decision: { id: 1, outcome: "offer", status: "proposed", proposed_by: "Rae", proposed_at: null, reason: "", against_panel: false },
      })
    ).toBe("An admin other than Rae approves or returns the offer.");
    expect(nextStep({ ...base, stage: "on_hold" })).toMatch(/Release the hold/);
    expect(nextStep({ ...base, stage: "offered" })).toMatch(/send the approved offer/);
    expect(nextStep({ ...base, stage: "offered" }, "sent")).toMatch(/Wait for the candidate/);
    expect(nextStep({ ...base, stage: "hired" })).toMatch(/accepted/);
    expect(nextStep({ ...base, stage: "offer_declined" })).toMatch(/declined/);
    expect(nextStep({ ...base, stage: "rejected" })).toMatch(/feedback/);
  });
});

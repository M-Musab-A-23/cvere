import { describe, expect, it } from "vitest";
import { INTERVIEWER_TABS, STAFF_TABS, labelFor, resolveTab, tabsFor } from "./constants";

describe("tabsFor", () => {
  it("gives staff all eight tabs and an interviewer four", () => {
    expect(tabsFor(true).map((t) => t.id)).toEqual(["overview", "assessment", "verification", "cv", "interviews", "decision", "notes", "timeline"]);
    expect(tabsFor(false).map((t) => t.id)).toEqual(["assessment", "verification", "interviews", "notes"]);
  });
});

describe("resolveTab", () => {
  it("uses the requested tab when the role has it", () => {
    expect(resolveTab(STAFF_TABS, "notes")).toBe("notes");
    expect(resolveTab(INTERVIEWER_TABS, "interviews")).toBe("interviews");
  });

  it("falls back to the first tab of the role for no tab or an unknown one", () => {
    expect(resolveTab(STAFF_TABS, null)).toBe("overview");
    expect(resolveTab(STAFF_TABS, "nonsense")).toBe("overview");
    expect(resolveTab(INTERVIEWER_TABS, null)).toBe("assessment");
  });

  it("falls back for a tab only staff have, when an interviewer asks for it", () => {
    for (const id of ["overview", "cv", "decision", "timeline"]) expect(resolveTab(INTERVIEWER_TABS, id), id).toBe("assessment");
  });
});

describe("labelFor", () => {
  it("pads the application id to the blinded code", () => {
    expect(labelFor(12)).toBe("CV-000012");
    expect(labelFor("7")).toBe("CV-000007");
  });
});

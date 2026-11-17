import { describe, expect, it } from "vitest";
import { rubricSource, rubricStatusLabel } from "./rubricLabels";

describe("rubric labels", () => {
  it("names where a rubric came from in words", () => {
    expect(rubricSource("llm")?.label).toBe("Suggested");
    expect(rubricSource("fallback")?.label).toBe("Template");
    expect(rubricSource("manual")?.label).toBe("Edited");
  });

  it("shows nothing for a missing or unknown source rather than the raw value", () => {
    expect(rubricSource(null)).toBeNull();
    expect(rubricSource("something_new")).toBeNull();
  });

  it("capitalises every status", () => {
    expect(["generating", "draft", "approved", "failed"].map(rubricStatusLabel)).toEqual(["Generating", "Draft", "Approved", "Failed"]);
  });
});

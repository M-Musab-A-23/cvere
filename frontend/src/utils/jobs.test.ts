import { describe, expect, it } from "vitest";
import { closesLabel, describeJob, employmentLabel } from "./jobs";

describe("describeJob", () => {
  it("treats a short line without closing punctuation as a heading", () => {
    const blocks = describeJob("About the role\n\nYou will build APIs.\n\nWhat you need\n\nPython and SQL.");
    expect(blocks.map((b) => b.kind)).toEqual(["heading", "paragraph", "heading", "paragraph"]);
  });

  it("never makes the last block a heading, and keeps sentences as paragraphs", () => {
    const blocks = describeJob("Short closing line");
    expect(blocks).toEqual([{ kind: "paragraph", text: "Short closing line" }]);
    expect(describeJob("This is a full sentence.\n\nAnother one here.").every((b) => b.kind === "paragraph")).toBe(true);
  });

  it("returns nothing for an empty description", () => {
    expect(describeJob("  \n\n ")).toEqual([]);
  });
});

describe("closesLabel", () => {
  it("formats the closing date, with or without the year", () => {
    expect(closesLabel("2026-11-30")).toBe("Closes 30 Nov");
    expect(closesLabel("2026-11-30", true)).toBe("Closes 30 Nov 2026");
  });

  it("is null when there is no closing date", () => {
    expect(closesLabel(null)).toBeNull();
  });
});

describe("employmentLabel", () => {
  it("names known types and passes unknown ones through", () => {
    expect(employmentLabel("full_time")).toBe("Full time");
    expect(employmentLabel("freelance")).toBe("freelance");
  });
});

import { describe, expect, it } from "vitest";
import { EVIDENCE_SOURCES, EVIDENCE_SOURCE_LABELS, evidenceSourceLabel } from "./evidenceSources";

describe("evidence sources", () => {
  it("gives every source a readable label", () => {
    expect(EVIDENCE_SOURCES.map(evidenceSourceLabel)).toEqual(["CV", "Links", "Code repositories", "Publications", "Certifications", "Interview"]);
    expect(Object.keys(EVIDENCE_SOURCE_LABELS).sort()).toEqual([...EVIDENCE_SOURCES].sort());
  });

  it("turns an unknown code into words instead of showing it as it is", () => {
    expect(evidenceSourceLabel("work_samples")).toBe("Work samples");
  });
});

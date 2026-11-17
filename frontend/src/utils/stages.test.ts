import { describe, expect, it } from "vitest";
import { STAGE_LABELS, stageLabel, stageTone } from "./stages";

describe("stages", () => {
  it("labels every stage with a capital letter, hired included", () => {
    expect(stageLabel("hired")).toBe("Hired");
    expect(stageLabel("interview_scheduled")).toBe("Interview scheduled");
    for (const label of Object.values(STAGE_LABELS)) expect(label.charAt(0)).toMatch(/[A-Z]/);
  });

  it("turns an unknown stage into words instead of showing the code", () => {
    expect(stageLabel("on_watch")).toBe("On watch");
  });

  it("shows a rejection in the neutral tone, never red", () => {
    expect(stageTone("rejected")).toBe("neutral");
    for (const stage of Object.keys(STAGE_LABELS)) expect(stageTone(stage)).not.toBe("danger");
  });

  it("is neutral for a stage it has no tone for", () => {
    expect(stageTone("applied")).toBe("neutral");
    expect(stageTone("hired")).toBe("success");
  });
});

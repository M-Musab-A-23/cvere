import { describe, expect, it } from "vitest";
import { movedMessage } from "./messages";

describe("movedMessage", () => {
  it("names the card and both lanes", () => {
    expect(movedMessage("CV-000004", "Shortlisted", "Screened")).toBe("CV-000004 moved from Shortlisted to Screened");
  });
});

import { describe, expect, it } from "vitest";
import {
  PARSE_FLAG_LABELS,
  attentionFlagCount,
  blockedLinks,
  parseActionLabel,
  parseFlagLabel,
  severityLabel,
  severityTone,
  sortParseFlags,
} from "./parseFlags";

describe("parse flag labels", () => {
  it("labels every type the parser raises in words", () => {
    expect(parseFlagLabel({ type: "hidden_text", method: "white_text" })).toBe("Hidden text");
    expect(parseFlagLabel({ type: "prompt_injection", method: "pattern:ignore" })).toBe("Instruction to the screener");
    expect(parseFlagLabel({ type: "unicode_trick", method: "unicode:invisible stripped" })).toBe("Invisible characters");
    expect(parseFlagLabel({ type: "malicious_link", method: "blocked" })).toBe("Blocked link");
  });

  it("names the check behind a suspicious link", () => {
    expect(parseFlagLabel({ type: "suspicious_link", method: "shortener" })).toBe("Shortened link");
    expect(parseFlagLabel({ type: "suspicious_link", method: "anchor_mismatch" })).toBe("Link text does not match the address");
    expect(parseFlagLabel({ type: "suspicious_link", method: "punycode" })).toBe("Look-alike web address");
    expect(parseFlagLabel({ type: "suspicious_link", method: "something_new" })).toBe("Suspicious link");
  });

  it("turns an unknown type into words instead of showing the code", () => {
    expect(parseFlagLabel({ type: "odd_font_trick", method: "" })).toBe("Odd font trick");
  });

  it("starts every label with a capital and never shows a code", () => {
    for (const label of Object.values(PARSE_FLAG_LABELS)) {
      expect(label.charAt(0)).toMatch(/[A-Z]/);
      expect(label).not.toMatch(/_/);
    }
  });

  it("says what was done with the flagged text", () => {
    expect(parseActionLabel("removed")).toBe("Removed before screening");
    expect(parseActionLabel("blocked")).toBe("Blocked, never opened");
    expect(parseActionLabel("passed")).toBe("Kept, for you to check");
    expect(parseActionLabel("held_back")).toBe("Held back");
  });
});

describe("severity", () => {
  it("is critical for HIGH, a warning for MEDIUM and neutral for LOW", () => {
    expect(severityTone("HIGH")).toBe("danger");
    expect(severityTone("MEDIUM")).toBe("warning");
    expect(severityTone("LOW")).toBe("neutral");
    expect(severityTone("UNKNOWN")).toBe("neutral");
  });

  it("is written in words", () => {
    expect(severityLabel("HIGH")).toBe("High");
    expect(severityLabel("MEDIUM")).toBe("Medium");
    expect(severityLabel("LOW")).toBe("Low");
  });

  it("counts only HIGH and MEDIUM as needing attention", () => {
    expect(attentionFlagCount(undefined)).toBe(0);
    expect(attentionFlagCount([{ severity: "LOW" }])).toBe(0);
    expect(attentionFlagCount([{ severity: "HIGH" }, { severity: "MEDIUM" }, { severity: "LOW" }])).toBe(2);
  });

  it("sorts the most severe first and keeps the parser's order otherwise", () => {
    const flags = [
      { severity: "LOW" as const, id: 1 },
      { severity: "HIGH" as const, id: 2 },
      { severity: "MEDIUM" as const, id: 3 },
      { severity: "HIGH" as const, id: 4 },
    ];
    expect(sortParseFlags(flags).map((f) => f.id)).toEqual([2, 4, 3, 1]);
  });
});

describe("blockedLinks", () => {
  it("reads only the blocked links from a profile, whatever its shape", () => {
    expect(blockedLinks(null)).toEqual([]);
    expect(blockedLinks({ links: "nope" })).toEqual([]);
    const bad = { url: "http://evil.test/x", status: "blocked" };
    expect(blockedLinks({ links: [{ url: "https://github.com/x", status: "ok" }, bad, null] })).toEqual([bad]);
  });
});

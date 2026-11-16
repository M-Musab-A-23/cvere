import { describe, expect, it } from "vitest";
import { exactTime, relativeTime } from "./relativeTime";

const NOW = new Date("2026-11-16T12:00:00Z");

describe("relativeTime", () => {
  it("says just now for the last few seconds", () => {
    expect(relativeTime("2026-11-16T11:59:40Z", NOW)).toBe("just now");
  });

  it("counts minutes, hours and days back", () => {
    expect(relativeTime("2026-11-16T11:55:00Z", NOW)).toBe("5 minutes ago");
    expect(relativeTime("2026-11-16T09:00:00Z", NOW)).toBe("3 hours ago");
    expect(relativeTime("2026-11-15T12:00:00Z", NOW)).toBe("yesterday");
    expect(relativeTime("2026-11-02T12:00:00Z", NOW)).toBe("2 weeks ago");
  });

  it("is empty for a missing or unreadable date", () => {
    expect(relativeTime(null, NOW)).toBe("");
    expect(relativeTime("not a date", NOW)).toBe("");
  });

  it("gives the exact time for the title", () => {
    expect(exactTime("2026-11-16T09:00:00Z")).not.toBe("");
  });
});

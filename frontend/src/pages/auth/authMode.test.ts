import { describe, expect, it } from "vitest";
import {
  announcementFor,
  bladeTransform,
  BLADE_SHIFT_PERCENT,
  innerTransform,
  INNER_SHIFT_PERCENT,
  modeForPath,
} from "./authMode";

describe("modeForPath", () => {
  it("is request access only for /register", () => {
    expect(modeForPath("/register")).toBe("request");
    expect(modeForPath("/register/")).toBe("request");
    expect(modeForPath("/login")).toBe("signin");
    expect(modeForPath("/anything-else")).toBe("signin");
  });
});

describe("blade position", () => {
  it("rests at zero for sign in and 500px of the 1120px card to the left for request access", () => {
    expect(bladeTransform("signin")).toBe("translateX(0)");
    expect(bladeTransform("request")).toMatch(/^translateX\(-60\.24/);
    expect(BLADE_SHIFT_PERCENT).toBeCloseTo(60.2, 1);
    expect(830 * (BLADE_SHIFT_PERCENT / 100)).toBeCloseTo(500, 6);
  });

  it("is cancelled exactly by the inner layer, so the text stays where it is in the card", () => {
    expect(innerTransform("signin")).toBe("translateX(0)");
    expect(1120 * (INNER_SHIFT_PERCENT / 100)).toBeCloseTo(500, 6);
  });
});

describe("announcements", () => {
  it("names the form that is now showing", () => {
    expect(announcementFor("request")).toBe("Request access form");
    expect(announcementFor("signin")).toBe("Sign in form");
  });
});

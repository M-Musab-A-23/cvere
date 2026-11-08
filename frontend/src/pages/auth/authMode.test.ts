import { describe, expect, it } from "vitest";
import {
  announcementFor,
  bladeTransform,
  BLADE_LEFT,
  BLADE_SHIFT_PERCENT,
  BLADE_TOP_EDGE,
  BLADE_WIDTH,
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
  it("rests at zero for sign in and one blade width to the left for request access", () => {
    expect(bladeTransform("signin")).toBe("translateX(0)");
    expect(bladeTransform("request")).toBe("translateX(-100%)");
    expect(BLADE_SHIFT_PERCENT).toBe(100);
  });

  it("covers no more than the right half plus its slant at rest, in either state", () => {
    const shift = (BLADE_SHIFT_PERCENT / 100) * BLADE_WIDTH;
    // Sign in: top edge from 50% to 106%, so the dark side begins at 50% on the top row.
    expect(BLADE_LEFT).toBe(0.5);
    expect(BLADE_LEFT + BLADE_TOP_EDGE).toBeCloseTo(1.06, 6);
    // Request access: the blade's right edge runs from 44% (top) to 50% (bottom).
    const topRight = BLADE_LEFT - shift + BLADE_TOP_EDGE;
    const bottomRight = BLADE_LEFT - shift + BLADE_WIDTH;
    expect(topRight).toBeCloseTo(0.44, 6);
    expect(bottomRight).toBeCloseTo(0.5, 6);
  });

  it("is cancelled exactly by the inner layer, so the text stays where it is in the card", () => {
    expect(innerTransform("signin")).toBe("translateX(0)");
    expect(innerTransform("request")).toBe("translateX(62%)");
    // Blade moves -62% of the card width; the inner layer, as wide as the card, moves +62%.
    expect(-(BLADE_SHIFT_PERCENT / 100) * BLADE_WIDTH + INNER_SHIFT_PERCENT / 100).toBeCloseTo(0, 12);
  });
});

describe("announcements", () => {
  it("names the form that is now showing", () => {
    expect(announcementFor("request")).toBe("Request access form");
    expect(announcementFor("signin")).toBe("Sign in form");
  });
});

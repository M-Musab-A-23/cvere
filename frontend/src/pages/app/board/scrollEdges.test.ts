import { describe, expect, it } from "vitest";
import { scrollEdges } from "./scrollEdges";

describe("scrollEdges", () => {
  it("shows no side when all the lanes fit", () => {
    expect(scrollEdges(0, 1200, 1200)).toEqual({ left: false, right: false });
  });

  it("shows only the right side at the start of lanes wider than the panel", () => {
    expect(scrollEdges(0, 1000, 1500)).toEqual({ left: false, right: true });
  });

  it("shows both sides in the middle", () => {
    expect(scrollEdges(200, 1000, 1500)).toEqual({ left: true, right: true });
  });

  it("shows only the left side at the end", () => {
    expect(scrollEdges(500, 1000, 1500)).toEqual({ left: true, right: false });
  });

  it("treats a fraction of a pixel as the end", () => {
    expect(scrollEdges(499.4, 1000, 1500)).toEqual({ left: true, right: false });
    expect(scrollEdges(0.5, 1000, 1500)).toEqual({ left: false, right: true });
  });
});

import { describe, expect, it } from "vitest";
import { formatPercentTotal, formatWeight, fromPercentInput, toPercentInput } from "./weights";

describe("weights", () => {
  it("shows a fraction as a whole percentage", () => {
    expect(formatWeight(0.267)).toBe("27%");
    expect(formatWeight(1)).toBe("100%");
  });

  it("turns a fraction into a percentage field and back", () => {
    expect(toPercentInput(0.2667)).toBe("26.67");
    expect(toPercentInput(0.5)).toBe("50");
    expect(fromPercentInput("26.67")).toBeCloseTo(0.2667, 6);
    expect(fromPercentInput("")).toBe(0);
    expect(fromPercentInput("x")).toBe(0);
  });

  it("rounds a total of percentages to one decimal place", () => {
    expect(formatPercentTotal(99.999)).toBe("100%");
    expect(formatPercentTotal(87.54)).toBe("87.5%");
  });
});

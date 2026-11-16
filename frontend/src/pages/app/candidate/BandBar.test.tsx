import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { BandBar, bandGeometry } from "./BandBar";

describe("bandGeometry", () => {
  it("places the band at its low end with its width, and the fit at its score", () => {
    expect(bandGeometry(62.4, [50, 75])).toEqual({ left: "50%", width: "25%", fit: "62.4%" });
  });
  it("keeps a very narrow band at least 1% wide", () => {
    expect(bandGeometry(80, [80, 80]).width).toBe("1%");
    expect(bandGeometry(80, [80, 80.4]).width).toBe("1%");
  });
});

describe("BandBar", () => {
  it("names the fit and its plausible range", () => {
    render(<BandBar fit={62.4} band={[50.2, 74.6]} />);
    expect(screen.getByRole("img", { name: "Fit 62, plausible range 50 to 75" })).toBeInTheDocument();
  });

  // The ranking tab draws the same bar, so the two never disagree about a candidate.
  it.each([
    [62.4, [50, 75], "50%", "25%"],
    [10, [0, 100], "0%", "100%"],
    [88, [88, 88], "88%", "1%"],
    [45.5, [40.25, 48.75], "40.25%", "8.5%"],
    [0, [0, 0.5], "0%", "1%"],
  ] as Array<[number, [number, number], string, string]>)("draws fit %s with band %j at its place", (fit, band, left, width) => {
    const { container } = render(<BandBar fit={fit} band={band} />);
    const drawn = container.querySelector("[data-band]") as HTMLElement;
    const dot = container.querySelector("[data-fit]") as HTMLElement;
    expect(drawn.style.left).toBe(left);
    expect(drawn.style.width).toBe(width);
    expect(dot.style.left).toBe(`${fit}%`);
  });
});

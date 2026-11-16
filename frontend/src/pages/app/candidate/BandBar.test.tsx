import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { BandBar as OldBandBar } from "../../recruiter/ranking/RankingTab.jsx";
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

  // The same maths as the ranking tab's bar, so the two never disagree about a candidate.
  it.each([
    [62.4, [50, 75]],
    [10, [0, 100]],
    [88, [88, 88]],
    [45.5, [40.25, 48.75]],
    [0, [0, 0.5]],
  ] as Array<[number, [number, number]]>)("matches the old bar for fit %s and band %j", (fit, band) => {
    const next = render(<BandBar fit={fit} band={band} />).container;
    const old = render(<OldBandBar fit={fit} band={band} />).container;
    const oldBand = old.querySelector(".range-bar__band") as HTMLElement;
    const oldFit = old.querySelector(".range-bar__fit") as HTMLElement;
    const newBand = next.querySelector("[data-band]") as HTMLElement;
    const newFit = next.querySelector("[data-fit]") as HTMLElement;
    expect(newBand.style.left).toBe(oldBand.style.left);
    expect(newBand.style.width).toBe(oldBand.style.width);
    expect(newFit.style.left).toBe(oldFit.style.left);
    expect(next.querySelector("[role=img]")?.getAttribute("aria-label")).toBe(old.querySelector("[role=img]")?.getAttribute("aria-label"));
  });
});

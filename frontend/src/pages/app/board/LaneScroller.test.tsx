import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { LaneScroller } from "./LaneScroller";

// jsdom has no layout, so the sizes of the scrolling row are set by hand.
function size(clientWidth: number, scrollWidth: number) {
  Object.defineProperty(HTMLElement.prototype, "clientWidth", { configurable: true, get: () => clientWidth });
  Object.defineProperty(HTMLElement.prototype, "scrollWidth", { configurable: true, get: () => scrollWidth });
}
afterEach(() => {
  delete (HTMLElement.prototype as unknown as Record<string, unknown>).clientWidth;
  delete (HTMLElement.prototype as unknown as Record<string, unknown>).scrollWidth;
});

const region = () => screen.getByRole("region", { name: "Pipeline lanes" });

describe("LaneScroller", () => {
  it("is a focusable region that scrolls sideways", () => {
    size(1000, 1000);
    render(<LaneScroller>lanes</LaneScroller>);
    expect(region()).toHaveAttribute("tabindex", "0");
    expect(region()).toHaveClass("overflow-x-auto", "relative");
  });

  it("has no fade when all the lanes fit", () => {
    size(1000, 1000);
    render(<LaneScroller>lanes</LaneScroller>);
    expect(region()).not.toHaveAttribute("data-more-right");
  });

  it("fades the right edge when more lanes are out of sight, and the left once scrolled", () => {
    size(1000, 1500);
    render(<LaneScroller>lanes</LaneScroller>);
    expect(region()).toHaveAttribute("data-more-right", "true");
    expect(region()).not.toHaveAttribute("data-more-left");
    region().scrollLeft = 200;
    act(() => {
      fireEvent.scroll(region());
    });
    expect(region()).toHaveAttribute("data-more-left", "true");
    expect(region()).toHaveAttribute("data-more-right", "true");
    region().scrollLeft = 500;
    act(() => {
      fireEvent.scroll(region());
    });
    expect(region()).not.toHaveAttribute("data-more-right");
    expect(region()).toHaveAttribute("data-more-left", "true");
  });
});

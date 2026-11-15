import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { CardBadges } from "./CardBadges";

const base = { tier: "possible_match", flags: [] as string[], suggested: false };

describe("CardBadges", () => {
  it("shows the tier, and Not assessed when there is none", () => {
    const { rerender } = render(<CardBadges card={base} />);
    expect(screen.getByText("Possible match")).toBeInTheDocument();
    rerender(<CardBadges card={{ ...base, tier: null }} />);
    expect(screen.getByText("Not assessed")).toBeInTheDocument();
  });

  it("shows Suggested and the stage detail when given", () => {
    render(<CardBadges card={{ ...base, suggested: true }} subLabel="Scheduled" />);
    expect(screen.getByText("Suggested")).toBeInTheDocument();
    expect(screen.getByText("Scheduled")).toBeInTheDocument();
  });

  it("names each flag for a screen reader and keeps the short word on screen", () => {
    render(<CardBadges card={{ ...base, flags: ["must_have_gap", "ownership_check"] }} />);
    expect(screen.getByLabelText("Must-have gap")).toHaveTextContent("Gap");
    expect(screen.getByLabelText("Ownership check")).toHaveTextContent("Owner");
  });

  it("never shows missing evidence as negative: Insufficient evidence is neutral, not red", () => {
    render(<CardBadges card={{ ...base, tier: "insufficient_evidence" }} />);
    const badge = screen.getByText("Insufficient evidence");
    expect(badge).toHaveClass("text-ink-muted");
    expect(badge.className).not.toMatch(/danger/);
  });

  it("shows only an unlikely match in the danger tone", () => {
    render(<CardBadges card={{ ...base, tier: "unlikely_match" }} />);
    expect(screen.getByText("Unlikely match")).toHaveClass("text-status-danger");
  });

  it("wraps its badges instead of overflowing", () => {
    const { container } = render(<CardBadges card={{ ...base, suggested: true, flags: ["must_have_gap"] }} subLabel="Pending approval" />);
    expect(container.firstElementChild).toHaveClass("flex-wrap");
  });
});

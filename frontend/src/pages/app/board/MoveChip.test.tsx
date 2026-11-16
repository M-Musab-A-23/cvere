import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { MoveChip } from "./MoveChip";

describe("MoveChip", () => {
  it("asks for a lane when the card is over none", () => {
    render(<MoveChip chip={{ kind: "none" }} />);
    const chip = screen.getByTestId("move-chip");
    expect(chip).toHaveTextContent("Drag to a lane");
    expect(chip).toHaveClass("bg-tint-neutral-bg");
  });

  it("shows the source, an arrow icon and the target in the accent tone over an allowed lane", () => {
    render(<MoveChip chip={{ kind: "allowed", from: "Shortlisted", to: "Screened" }} />);
    const chip = screen.getByTestId("move-chip");
    expect(chip).toHaveTextContent("ShortlistedScreened");
    expect(chip.querySelector("svg")).toBeInTheDocument();
    expect(chip).not.toHaveTextContent("->");
    expect(chip).toHaveClass("bg-tint-accent-bg");
  });

  it("says the card cannot move there, in the neutral tone, over a blocked lane", () => {
    render(<MoveChip chip={{ kind: "blocked", to: "Rejected" }} />);
    const chip = screen.getByTestId("move-chip");
    expect(chip).toHaveTextContent("Can't move to Rejected");
    expect(chip).toHaveClass("bg-tint-neutral-bg");
  });
});

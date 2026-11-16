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
});

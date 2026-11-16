import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { DragOverlayCard } from "./DragOverlayCard";
import { COLUMNS, MOVES, card } from "./testData";

const shortlisted = card(4, { stage: "shortlisted" });

function show(overKey: string | null) {
  render(
    <MemoryRouter>
      <DragOverlayCard card={shortlisted} overKey={overKey} columns={COLUMNS} moves={MOVES} />
    </MemoryRouter>
  );
  return screen.getByTestId("move-chip");
}

describe("DragOverlayCard", () => {
  it("asks for a lane when the card is over none", () => {
    expect(show(null)).toHaveTextContent("Drag to a lane");
  });

  it("names both lanes over an allowed lane", () => {
    expect(show("screened")).toHaveTextContent("ShortlistedScreened");
  });

  it("says it cannot move over a blocked lane", () => {
    expect(show("rejected")).toHaveTextContent("Can't move to Rejected");
  });
});

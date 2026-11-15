import { render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { ConsiderWithGaps } from "./ConsiderWithGaps";
import { CARDS, card } from "./testData";

const renderGroup = (cards = CARDS) =>
  render(
    <MemoryRouter>
      <ConsiderWithGaps cards={cards} />
    </MemoryRouter>
  );

describe("ConsiderWithGaps", () => {
  it("shows nothing when no candidate is a possible match with a gap", () => {
    const { container } = renderGroup();
    expect(container).toBeEmptyDOMElement();
  });

  it("lists the gap candidates with a link and the gap named", () => {
    renderGroup([...CARDS, card(6, { consider_with_gaps: true, gaps: ["Python", "SQL"], flags: ["must_have_gap"] })]);
    const group = screen.getByRole("region", { name: "Consider, with gaps" });
    expect(within(group).getByRole("link", { name: "CV-000006" })).toHaveAttribute("href", "/app/applications/6");
    expect(within(group).getByText("Must-have gap: Python, SQL")).toBeInTheDocument();
  });
});

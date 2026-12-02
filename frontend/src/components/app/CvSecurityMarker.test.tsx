import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { BoardCardView } from "../../pages/app/board/BoardCardView";
import { card } from "../../pages/app/board/testData";
import { CvSecurityMarker } from "./CvSecurityMarker";

describe("CvSecurityMarker", () => {
  it("shows nothing without flags, or with only LOW ones", () => {
    const { container, rerender } = render(<CvSecurityMarker flags={undefined} />);
    expect(container).toBeEmptyDOMElement();
    rerender(<CvSecurityMarker flags={[{ severity: "LOW" }]} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("counts the HIGH and MEDIUM flags in its accessible name", () => {
    render(<CvSecurityMarker flags={[{ severity: "HIGH" }, { severity: "MEDIUM" }, { severity: "LOW" }]} />);
    expect(screen.getByRole("img", { name: "CV security flags: 2" })).toBeInTheDocument();
  });

  it("is shown on a board card that has a flag to look at", () => {
    render(
      <MemoryRouter>
        <BoardCardView card={card(1, { parse_flags: [{ severity: "MEDIUM" }] })} />
        <BoardCardView card={card(2)} />
      </MemoryRouter>
    );
    expect(screen.getAllByRole("img", { name: "CV security flags: 1" })).toHaveLength(1);
  });
});

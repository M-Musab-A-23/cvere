import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { CandidateHeaderRow } from "./CandidateHeaderRow";

describe("CandidateHeaderRow", () => {
  it("puts the actions beside the title from 1024px and under it below", () => {
    render(<CandidateHeaderRow title={<h1>CV-000007</h1>} actions={<button type="button">Shortlist</button>} />);
    const row = screen.getByTestId("candidate-header-row");
    expect(row.className).toMatch(/\bflex-col\b/);
    expect(row.className).toMatch(/lg:flex-row/);
    expect(row.className).toMatch(/lg:justify-between/);
    expect(row.children[0]).toContainElement(screen.getByRole("heading", { name: "CV-000007" }));
    expect(row.children[1]).toContainElement(screen.getByRole("button", { name: "Shortlist" }));
  });
});

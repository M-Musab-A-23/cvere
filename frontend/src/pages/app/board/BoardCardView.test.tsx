import { render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { BoardCardView } from "./BoardCardView";
import { card } from "./testData";

function renderCard(props: Partial<React.ComponentProps<typeof BoardCardView>> = {}) {
  return render(
    <MemoryRouter>
      <BoardCardView card={card(1, { tier: "strong_match", suggested: true, note_count: 2 })} {...props} />
    </MemoryRouter>
  );
}

describe("BoardCardView", () => {
  it("shows the blinded code as a link to the candidate page", () => {
    renderCard();
    const group = screen.getByRole("group", { name: "CV-000001" });
    expect(within(group).getByRole("link", { name: "CV-000001" })).toHaveAttribute("href", "/app/candidates/1");
  });

  it("shows fit, coverage and notes, rounded", () => {
    renderCard({ card: card(1, { fit_adjusted: 73.6, coverage: 0.876, note_count: 3 }) });
    expect(screen.getByText("74")).toBeInTheDocument();
    expect(screen.getByText("88%")).toBeInTheDocument();
    expect(screen.getByLabelText("3 notes")).toHaveTextContent("3");
  });

  it("shows a dash where there is no score yet", () => {
    renderCard({ card: card(5, { fit_adjusted: null, coverage: null, tier: null }) });
    expect(screen.getAllByText("-")).toHaveLength(2);
    expect(screen.getByText("Not assessed")).toBeInTheDocument();
  });

  it("shows the tier, the suggestion and the stage detail", () => {
    renderCard({ subLabel: "Scheduled" });
    expect(screen.getByText("Strong match")).toBeInTheDocument();
    expect(screen.getByText("Suggested")).toBeInTheDocument();
    expect(screen.getByText("Scheduled")).toBeInTheDocument();
  });

  it("never shows a name, only the reference", () => {
    const { container } = renderCard();
    expect(container).not.toHaveTextContent(/name/i);
  });

  it("puts the actions next to the code and passes other props to the root", () => {
    renderCard({ actions: <button>Menu</button>, "data-extra": "yes" } as never);
    expect(screen.getByRole("button", { name: "Menu" })).toBeInTheDocument();
    expect(screen.getByRole("group", { name: "CV-000001" })).toHaveAttribute("data-extra", "yes");
  });

  it("turns into a dashed slot labelled with the source lane while dragging", () => {
    renderCard({ dragging: true, sourceLabel: "Shortlisted" });
    const group = screen.getByRole("group", { name: "CV-000001" });
    expect(group).toHaveClass("border-dashed", "border-focus");
    expect(screen.getByTestId("drag-slot")).toHaveTextContent("From Shortlisted");
  });

  it("tilts the copy that follows the pointer and raises it, with neither under reduced motion", () => {
    renderCard({ overlay: true });
    const root = document.querySelector("[data-card-id]") as HTMLElement;
    expect(root).toHaveClass("cursor-grabbing", "shadow-card-hover", "[transform:rotate(2deg)]");
    expect(root).toHaveClass("motion-reduce:shadow-none", "motion-reduce:[transform:none]");
  });

  it("hides the copy that follows the pointer from assistive technology and the tab order", () => {
    renderCard({ overlay: true });
    const root = document.querySelector("[data-card-id]") as HTMLElement;
    expect(root).toHaveAttribute("aria-hidden", "true");
    expect(within(root).getByRole("link", { hidden: true, name: "CV-000001" })).toHaveAttribute("tabindex", "-1");
  });

  it("lifts on hover through the shared glass card rule, not its own transform", () => {
    renderCard();
    const root = screen.getByRole("group", { name: "CV-000001" });
    expect(root).toHaveAttribute("data-interactive");
    expect(root).toHaveClass("glass-card");
  });
});

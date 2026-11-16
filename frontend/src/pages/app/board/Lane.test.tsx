import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { EmptyLane } from "./EmptyLane";
import { Lane } from "./Lane";
import { COLUMNS } from "./testData";

const screened = COLUMNS[1];
const interview = COLUMNS[4];

describe("Lane", () => {
  it("is a region named by its title, with the count", () => {
    render(
      <Lane column={screened} count={2}>
        <li>one</li>
        <li>two</li>
      </Lane>
    );
    const lane = screen.getByRole("region", { name: "Screened" });
    expect(lane).toHaveTextContent("Candidates: 2");
    expect(screen.getAllByRole("listitem")).toHaveLength(2);
  });

  it("scrolls its cards inside itself", () => {
    render(
      <Lane column={screened} count={1}>
        <li>one</li>
      </Lane>
    );
    expect(screen.getByRole("list")).toHaveClass("overflow-y-auto");
  });

  it("shows the empty state, and says so when a filter hides everything", () => {
    const { rerender } = render(<Lane column={screened} count={0} />);
    expect(screen.getByText("No candidates here")).toBeInTheDocument();
    rerender(<Lane column={screened} count={0} filtered />);
    expect(screen.getByText("No candidates match")).toBeInTheDocument();
  });

  it("says how candidates arrive in a lane nothing is dropped into", () => {
    const { rerender } = render(<Lane column={interview} count={0} />);
    expect(screen.getByText("Candidates move here when they book an interview")).toBeInTheDocument();
    rerender(
      <Lane column={interview} count={1}>
        <li>one</li>
      </Lane>
    );
    expect(screen.getByText("Candidates move here when they book an interview")).toBeInTheDocument();
  });

  it("passes the ref and other props to the root, where a drop target attaches", () => {
    let node: HTMLElement | null = null;
    render(<Lane ref={(el) => (node = el)} column={screened} count={0} data-over="yes" />);
    expect(node).toBe(screen.getByTestId("column-screened"));
    expect(screen.getByTestId("column-screened")).toHaveAttribute("data-over", "yes");
  });
});

describe("EmptyLane", () => {
  it("keeps the note out of the filtered message", () => {
    render(<EmptyLane filtered note="Some note" />);
    expect(screen.queryByText("Some note")).not.toBeInTheDocument();
  });
});

describe("Lane while a card is dragged", () => {
  it("shows an allowed lane with a dashed accent border, a tint and the subtitle", () => {
    render(<Lane column={screened} count={0} state="allowed" />);
    const lane = screen.getByTestId("column-screened");
    expect(lane).toHaveAttribute("data-state", "allowed");
    expect(lane).toHaveClass("border-2", "border-dashed", "border-focus", "bg-tint-accent-bg");
    expect(screen.getByText("Drop here to move")).toBeInTheDocument();
  });

  it("shows no subtitle when nothing is dragged", () => {
    render(<Lane column={screened} count={0} />);
    expect(screen.queryByText("Drop here to move")).not.toBeInTheDocument();
  });

  it("raises an active lane with a solid accent border and a stronger tint, and names the target", () => {
    render(<Lane column={screened} count={0} state="active" />);
    const lane = screen.getByTestId("column-screened");
    expect(lane).toHaveAttribute("data-state", "active");
    expect(lane).toHaveClass("border-solid", "border-focus", "bg-tint-accent-border", "-translate-y-1", "shadow-card-hover");
    expect(screen.getByText("Release to move to Screened")).toBeInTheDocument();
  });

  it("gives every state the same border width, so no lane changes size", () => {
    for (const state of ["idle", "source", "allowed", "active", "blocked"] as const) {
      const { unmount } = render(<Lane column={screened} count={0} state={state} />);
      expect(screen.getByTestId("column-screened")).toHaveClass("border-2", "p-2");
      unmount();
    }
  });

  it("fades a blocked lane, shows a lock and the reason, and marks it disabled", () => {
    render(<Lane column={screened} count={0} state="blocked" sourceLabel="Shortlisted" />);
    const lane = screen.getByTestId("column-screened");
    expect(lane).toHaveAttribute("data-state", "blocked");
    expect(lane).toHaveAttribute("aria-disabled", "true");
    expect(lane).toHaveClass("opacity-[0.45]");
    expect(screen.getByText("Not allowed from Shortlisted")).toBeInTheDocument();
    expect(lane.querySelector("svg")).toBeInTheDocument();
  });

  it("has no transition and no lift under reduced motion, only the colour states", () => {
    render(<Lane column={screened} count={0} state="active" />);
    expect(screen.getByTestId("column-screened")).toHaveClass("motion-reduce:transition-none", "motion-reduce:translate-y-0");
  });
});

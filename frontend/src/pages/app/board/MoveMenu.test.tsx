import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, api } from "../../../api.js";
import { ToastProvider } from "../../../components/ui/Toast";
import BoardPage from "./BoardPage";
import { MoveMenu } from "./MoveMenu";
import { laneChoices } from "./moves";
import { CARDS, COLUMNS, MOVES, board } from "./testData";

function Harness({ stage = "screened", onChoose = () => {} }: { stage?: string; onChoose?: (key: string) => void }) {
  const [open, setOpen] = useState(false);
  return <MoveMenu label="CV-000001" choices={laneChoices({ stage }, COLUMNS, MOVES)} open={open} onOpenChange={setOpen} onChoose={onChoose} />;
}

describe("MoveMenu", () => {
  it("opens from the more button and lists the droppable lanes, disabling the ones the server does not allow", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    const button = screen.getByRole("button", { name: "Move CV-000001 to..." });
    expect(button).toHaveAttribute("aria-haspopup", "menu");
    expect(button).toHaveAttribute("aria-expanded", "false");
    await user.click(button);
    const menu = await screen.findByRole("menu", { name: "Move CV-000001 to" });
    expect(button).toHaveAttribute("aria-expanded", "true");
    const items = within(menu).getAllByRole("menuitem");
    expect(items.map((i) => i.getAttribute("aria-label"))).toEqual(["Applied", "Screened", "Shortlisted", "Rejected"]);
    expect(items.filter((i) => i.getAttribute("aria-disabled") === "true").map((i) => i.getAttribute("aria-label"))).toEqual(["Applied", "Screened"]);
    expect(within(menu).queryByRole("menuitem", { name: "Interview" })).not.toBeInTheDocument();
    expect(within(menu).queryByRole("menuitem", { name: "Decision" })).not.toBeInTheDocument();
  });

  it("shows the same lane states as dragging: allowed, blocked with a lock and the reason, and the current lane", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    await user.click(screen.getByRole("button", { name: "Move CV-000001 to..." }));
    const menu = await screen.findByRole("menu");
    const item = (name: string) => within(menu).getByRole("menuitem", { name });
    expect(item("Shortlisted")).toHaveAttribute("data-state", "allowed");
    expect(item("Rejected")).toHaveAttribute("data-state", "allowed");
    expect(item("Screened")).toHaveAttribute("data-state", "source");
    expect(item("Screened")).toHaveAccessibleDescription("Current");
    expect(item("Applied")).toHaveAttribute("data-state", "blocked");
    expect(item("Applied")).toHaveAccessibleDescription("Not allowed from Screened");
    expect(item("Applied").querySelector("svg")).toBeInTheDocument();
    expect(item("Applied")).toHaveClass("opacity-[0.45]");
  });

  it("highlights the allowed lane that has focus like an active lane", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    await user.click(screen.getByRole("button", { name: "Move CV-000001 to..." }));
    await waitFor(() => expect(screen.getByRole("menuitem", { name: "Shortlisted" })).toHaveFocus());
    expect(screen.getByRole("menuitem", { name: "Shortlisted" })).toHaveClass("focus:border-solid", "focus:border-focus", "focus:bg-tint-accent-border");
  });

  it("puts focus on the first lane that is allowed, and walks the allowed lanes with the arrow keys", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    await user.click(screen.getByRole("button", { name: "Move CV-000001 to..." }));
    await waitFor(() => expect(screen.getByRole("menuitem", { name: "Shortlisted" })).toHaveFocus());
    await user.keyboard("{ArrowDown}");
    expect(screen.getByRole("menuitem", { name: "Rejected" })).toHaveFocus();
    await user.keyboard("{ArrowDown}");
    expect(screen.getByRole("menuitem", { name: "Shortlisted" })).toHaveFocus();
    await user.keyboard("{ArrowUp}");
    expect(screen.getByRole("menuitem", { name: "Rejected" })).toHaveFocus();
  });

  it("chooses a lane with Enter and closes", async () => {
    const choose = vi.fn();
    const user = userEvent.setup();
    render(<Harness onChoose={choose} />);
    await user.click(screen.getByRole("button", { name: "Move CV-000001 to..." }));
    await waitFor(() => expect(screen.getByRole("menuitem", { name: "Shortlisted" })).toHaveFocus());
    await user.keyboard("{Enter}");
    expect(choose).toHaveBeenCalledWith("shortlisted");
  });

  it("does not choose a lane the server does not allow", async () => {
    const choose = vi.fn();
    const user = userEvent.setup();
    render(<Harness onChoose={choose} />);
    await user.click(screen.getByRole("button", { name: "Move CV-000001 to..." }));
    await user.click(await screen.findByRole("menuitem", { name: "Applied" }));
    expect(choose).not.toHaveBeenCalled();
  });

  it("closes on Escape and returns focus to the button", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    const button = screen.getByRole("button", { name: "Move CV-000001 to..." });
    await user.click(button);
    await screen.findByRole("menu");
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
    expect(button).toHaveFocus();
  });

  it("closes on a click outside", async () => {
    const user = userEvent.setup();
    render(
      <>
        <p>elsewhere</p>
        <Harness />
      </>
    );
    await user.click(screen.getByRole("button", { name: "Move CV-000001 to..." }));
    await screen.findByRole("menu");
    await user.click(screen.getByText("elsewhere"));
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
  });

  it("is not there at all for a card that cannot move", () => {
    render(<Harness stage="applied" />);
    expect(screen.queryByRole("button", { name: /Move CV-000001/ })).not.toBeInTheDocument();
    render(<Harness stage="interviewed" />);
    expect(screen.queryByRole("button", { name: /Move CV-000001/ })).not.toBeInTheDocument();
  });
});

describe("the menu on the board", () => {
  beforeEach(() => {
    vi.spyOn(api, "board").mockResolvedValue(board(CARDS));
    vi.spyOn(api, "jobs").mockResolvedValue([]);
    vi.spyOn(api, "decide").mockResolvedValue({});
  });
  afterEach(() => vi.restoreAllMocks());

  const renderBoard = () =>
    render(
      <MemoryRouter initialEntries={["/app/jobs/3/board"]}>
        <ToastProvider>
          <Routes>
            <Route path="/app/jobs/:jobId/board" element={<BoardPage />} />
          </Routes>
        </ToastProvider>
      </MemoryRouter>
    );
  const inLane = (key: string, label: string) => within(screen.getByTestId(`column-${key}`)).queryByRole("group", { name: label });

  it("moves a card with the same optimistic update as dragging, and gives the card focus again", async () => {
    const user = userEvent.setup();
    renderBoard();
    await screen.findByRole("group", { name: "CV-000001" });
    await user.click(screen.getByRole("button", { name: "Move CV-000001 to..." }));
    await user.click(await screen.findByRole("menuitem", { name: "Shortlisted" }));
    expect(api.decide).toHaveBeenCalledWith(1, "shortlist", undefined);
    expect(inLane("shortlisted", "CV-000001")).toBeInTheDocument();
    await waitFor(() => expect(screen.getByRole("group", { name: "CV-000001" })).toHaveFocus());
  });

  it("offers the same moves as dragging: none for a candidate in Applied", async () => {
    renderBoard();
    await screen.findByRole("group", { name: "CV-000005" });
    expect(screen.queryByRole("button", { name: "Move CV-000005 to..." })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Move CV-000003 to..." })).toBeInTheDocument();
  });

  it("opens the reason dialog from the menu when the move needs a reason", async () => {
    const user = userEvent.setup();
    renderBoard();
    await screen.findByRole("group", { name: "CV-000002" });
    await user.click(screen.getByRole("button", { name: "Move CV-000002 to..." }));
    await user.click(await screen.findByRole("menuitem", { name: "Rejected" }));
    expect(await screen.findByRole("dialog", { name: "Reject CV-000002" })).toBeInTheDocument();
    expect(api.decide).not.toHaveBeenCalled();
  });

  it("rolls a menu move back when the server refuses", async () => {
    vi.spyOn(api, "decide").mockRejectedValue(new ApiError("No", 409));
    const user = userEvent.setup();
    renderBoard();
    await screen.findByRole("group", { name: "CV-000001" });
    await user.click(screen.getByRole("button", { name: "Move CV-000001 to..." }));
    await user.click(await screen.findByRole("menuitem", { name: "Shortlisted" }));
    expect(await screen.findByText("CV-000001 was not moved: No")).toBeInTheDocument();
    expect(inLane("screened", "CV-000001")).toBeInTheDocument();
  });

  it("opens with the M key while the card has focus", async () => {
    const user = userEvent.setup();
    renderBoard();
    const group = await screen.findByRole("group", { name: "CV-000001" });
    act(() => group.focus());
    await user.keyboard("m");
    expect(await screen.findByRole("menu", { name: "Move CV-000001 to" })).toBeInTheDocument();
  });

  it("does not open the menu on M for a card that cannot move", async () => {
    const user = userEvent.setup();
    renderBoard();
    const group = await screen.findByRole("group", { name: "CV-000005" });
    act(() => group.focus());
    await user.keyboard("m");
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
  });

  it("shows the keyboard hint", async () => {
    renderBoard();
    expect(await screen.findByText("Drag a card, or press M to move with the keyboard")).toBeInTheDocument();
  });
});

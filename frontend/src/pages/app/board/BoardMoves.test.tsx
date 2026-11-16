import { act, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, api } from "../../../api.js";
import { ToastProvider } from "../../../components/ui/Toast";
import BoardPage from "./BoardPage";
import { CARDS, board } from "./testData";

// A real pointer drag cannot be made in jsdom (nothing has a size), so the tests keep the props the
// board hands to DndContext and call its handlers the way the library would.
const dnd = vi.hoisted(() => ({ props: null as null | Record<string, (event: unknown) => void> }));
vi.mock("@dnd-kit/core", async (original) => {
  const actual = await original<typeof import("@dnd-kit/core")>();
  return {
    ...actual,
    DndContext: (props: Record<string, never>) => {
      dnd.props = props;
      return <actual.DndContext {...props} />;
    },
  };
});

const drop = (id: number, over: string | null) =>
  act(() => dnd.props!.onDragEnd({ active: { id }, over: over ? { id: over } : null }));
const pick = (id: number) => act(() => dnd.props!.onDragStart({ active: { id } }));

function renderBoard() {
  return render(
    <MemoryRouter initialEntries={["/app/jobs/3/board"]}>
      <ToastProvider>
        <Routes>
          <Route path="/app/jobs/:jobId/board" element={<BoardPage />} />
        </Routes>
      </ToastProvider>
    </MemoryRouter>
  );
}

const lane = (key: string) => screen.getByTestId(`column-${key}`);
const inLane = (key: string, label: string) => within(lane(key)).queryByRole("group", { name: label });

beforeEach(() => {
  vi.spyOn(api, "board").mockResolvedValue(board(CARDS));
  vi.spyOn(api, "jobs").mockResolvedValue([]);
});
afterEach(() => vi.restoreAllMocks());

describe("dragging", () => {
  it("disables the lanes the card cannot go to while it is dragged, and never Interview or Decision", async () => {
    renderBoard();
    await screen.findByRole("group", { name: "CV-000001" });
    pick(1);
    expect(lane("shortlisted")).not.toHaveAttribute("aria-disabled");
    expect(lane("rejected")).not.toHaveAttribute("aria-disabled");
    expect(lane("applied")).toHaveAttribute("aria-disabled", "true");
    expect(lane("interview")).toHaveAttribute("aria-disabled", "true");
    expect(lane("decision")).toHaveAttribute("aria-disabled", "true");
    expect(within(lane("applied")).getByText("Not allowed from Screened")).toBeInTheDocument();
    act(() => dnd.props!.onDragCancel(null));
    expect(lane("applied")).not.toHaveAttribute("aria-disabled");
  });

  it("keeps Interview and Decision disabled for a card from any lane", async () => {
    renderBoard();
    await screen.findByRole("group", { name: "CV-000003" });
    for (const id of [3, 4, 5]) {
      pick(id);
      expect(lane("interview")).toHaveAttribute("aria-disabled", "true");
      expect(lane("decision")).toHaveAttribute("aria-disabled", "true");
      act(() => dnd.props!.onDragCancel(null));
    }
  });
});

describe("optimistic moves", () => {
  it("moves a card at once, asks the server, and confirms with a toast", async () => {
    let finish: (value: unknown) => void = () => {};
    vi.spyOn(api, "decide").mockReturnValue(new Promise((resolve) => (finish = resolve)));
    renderBoard();
    await screen.findByRole("group", { name: "CV-000001" });
    // CV-000001 was suggested, so shortlisting it needs no reason
    drop(1, "shortlisted");
    expect(inLane("shortlisted", "CV-000001")).toBeInTheDocument();
    expect(inLane("screened", "CV-000001")).not.toBeInTheDocument();
    expect(api.decide).toHaveBeenCalledWith(1, "shortlist", undefined);
    await act(async () => finish({}));
    expect(await screen.findByText("CV-000001 moved from Screened to Shortlisted")).toBeInTheDocument();
    expect(inLane("shortlisted", "CV-000001")).toBeInTheDocument();
  });

  it("puts the card back and shows the server's message in a toast when the server refuses", async () => {
    vi.spyOn(api, "decide").mockRejectedValue(new ApiError("Application 1 is 'rejected'", 409));
    renderBoard();
    await screen.findByRole("group", { name: "CV-000001" });
    drop(1, "shortlisted");
    expect(await screen.findByText("CV-000001 was not moved: Application 1 is 'rejected'")).toBeInTheDocument();
    expect(inLane("screened", "CV-000001")).toBeInTheDocument();
    expect(inLane("shortlisted", "CV-000001")).not.toBeInTheDocument();
  });

  it("does nothing for a drop where the server has no move", async () => {
    vi.spyOn(api, "decide").mockResolvedValue({});
    renderBoard();
    await screen.findByRole("group", { name: "CV-000001" });
    drop(1, "applied");
    drop(1, "interview");
    drop(1, "decision");
    drop(3, "rejected");
    drop(5, "screened");
    drop(1, null);
    drop(1, "screened");
    expect(api.decide).not.toHaveBeenCalled();
    expect(inLane("screened", "CV-000001")).toBeInTheDocument();
    expect(inLane("shortlisted", "CV-000003")).toBeInTheDocument();
  });

  it("ignores a second drop of a card whose move is still being sent", async () => {
    vi.spyOn(api, "decide").mockReturnValue(new Promise(() => {}));
    renderBoard();
    await screen.findByRole("group", { name: "CV-000001" });
    drop(1, "shortlisted");
    drop(1, "rejected");
    expect(api.decide).toHaveBeenCalledTimes(1);
  });

  it("makes no move on its own: nothing is sent until a person drops a card", async () => {
    vi.spyOn(api, "decide").mockResolvedValue({});
    renderBoard();
    await screen.findByRole("group", { name: "CV-000001" });
    pick(1);
    act(() => dnd.props!.onDragCancel(null));
    expect(api.decide).not.toHaveBeenCalled();
  });
});

describe("screen reader support", () => {
  it("describes how to pick up a card with the keyboard, in text each card points to", async () => {
    renderBoard();
    const group = await screen.findByRole("group", { name: "CV-000001" });
    // The library renders the text in a portal after the first paint.
    await waitFor(() => {
      const instructions = document.getElementById(group.getAttribute("aria-describedby") ?? "");
      expect(instructions).toHaveTextContent(/press Space or Enter/);
      expect(instructions).toHaveTextContent(/Move to menu/);
    });
    expect(group).toHaveAttribute("aria-roledescription", "draggable");
  });

  it("keeps a card a focusable group with its own link, not a button around a link", async () => {
    renderBoard();
    const group = await screen.findByRole("group", { name: "CV-000001" });
    expect(group).toHaveAttribute("tabindex", "0");
    expect(group).not.toHaveAttribute("aria-pressed");
    expect(within(group).getByRole("link", { name: "CV-000001" })).toBeInTheDocument();
  });

  it("has a live region for the drag announcements", async () => {
    renderBoard();
    await screen.findByRole("group", { name: "CV-000001" });
    await waitFor(() => expect(document.querySelector('[aria-live="assertive"]')).toBeInTheDocument());
  });
});

describe("the cursor while dragging", () => {
  it("shows the grabbing cursor on the page from pick up until the card is let go", async () => {
    renderBoard();
    await screen.findByRole("group", { name: "CV-000001" });
    expect(document.documentElement).not.toHaveClass("board-dragging");
    pick(1);
    expect(document.documentElement).toHaveClass("board-dragging");
    act(() => dnd.props!.onDragCancel(null));
    expect(document.documentElement).not.toHaveClass("board-dragging");
  });
});

describe("auto scroll", () => {
  it("scrolls the lanes when a card is dragged near their edge", async () => {
    renderBoard();
    await screen.findByRole("group", { name: "CV-000001" });
    expect(dnd.props!.autoScroll).toEqual({ threshold: { x: 0.15, y: 0.1 }, acceleration: 14 });
  });
});

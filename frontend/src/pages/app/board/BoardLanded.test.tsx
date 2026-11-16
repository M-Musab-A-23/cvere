import { act, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, api } from "../../../api.js";
import { ToastProvider } from "../../../components/ui/Toast";
import BoardPage from "./BoardPage";
import { CARDS, board } from "./testData";

// As in BoardMoves.test: a real drag cannot be made in jsdom, so the drop handler is called directly.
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

const motion = vi.hoisted(() => ({ reduce: false }));
vi.mock("motion/react", async (original) => ({
  ...(await original<typeof import("motion/react")>()),
  useReducedMotion: () => motion.reduce,
}));

const drop = (id: number, over: string) => act(() => dnd.props!.onDragEnd({ active: { id }, over: { id: over } }));
const scrollIntoView = vi.fn();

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

beforeEach(() => {
  scrollIntoView.mockReset();
  Element.prototype.scrollIntoView = scrollIntoView;
  vi.spyOn(api, "board").mockResolvedValue(board(CARDS));
  vi.spyOn(api, "jobs").mockResolvedValue([]);
});
afterEach(() => vi.restoreAllMocks());

describe("a moved card", () => {
  it("is scrolled into view in its new lane", async () => {
    vi.spyOn(api, "decide").mockResolvedValue({});
    renderBoard();
    await screen.findByRole("group", { name: "CV-000001" });
    drop(1, "shortlisted");
    expect(scrollIntoView).toHaveBeenCalledTimes(1);
    expect(scrollIntoView).toHaveBeenCalledWith({ behavior: "smooth", block: "nearest", inline: "nearest" });
    expect(scrollIntoView.mock.contexts[0]).toBe(screen.getByRole("group", { name: "CV-000001" }));
  });

  it("gets an accent outline that goes after about a second", async () => {
    vi.spyOn(api, "decide").mockResolvedValue({});
    renderBoard();
    await screen.findByRole("group", { name: "CV-000001" });
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      drop(1, "shortlisted");
      const moved = screen.getByRole("group", { name: "CV-000001" });
      expect(moved).toHaveAttribute("data-flash", "true");
      expect(moved).toHaveClass("outline", "outline-focus");
      expect(screen.getByRole("group", { name: "CV-000002" })).not.toHaveAttribute("data-flash");
      act(() => vi.advanceTimersByTime(1150));
      expect(screen.getByRole("group", { name: "CV-000001" })).toHaveAttribute("data-flash");
      act(() => vi.advanceTimersByTime(100));
      expect(screen.getByRole("group", { name: "CV-000001" })).not.toHaveAttribute("data-flash");
    } finally {
      vi.useRealTimers();
    }
  });

  it("returns without an outline, with the server's message, when the move is refused", async () => {
    vi.spyOn(api, "decide").mockRejectedValue(new ApiError("Application 1 is 'rejected'", 409));
    renderBoard();
    await screen.findByRole("group", { name: "CV-000001" });
    drop(1, "shortlisted");
    expect(await screen.findByText("CV-000001 was not moved: Application 1 is 'rejected'")).toBeInTheDocument();
    const back = screen.getByTestId("column-screened").querySelector('[data-card-id="1"]');
    expect(back).toBeInTheDocument();
    await waitFor(() => expect(back).not.toHaveAttribute("data-flash"));
    expect(scrollIntoView).toHaveBeenCalledTimes(2);
  });

  it("is scrolled into view at once under reduced motion", async () => {
    motion.reduce = true;
    try {
      vi.spyOn(api, "decide").mockResolvedValue({});
      renderBoard();
      await screen.findByRole("group", { name: "CV-000001" });
      drop(1, "shortlisted");
      expect(scrollIntoView).toHaveBeenCalledWith({ behavior: "auto", block: "nearest", inline: "nearest" });
    } finally {
      motion.reduce = false;
    }
  });
});

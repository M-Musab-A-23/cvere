import { act, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../../../api.js";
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
});

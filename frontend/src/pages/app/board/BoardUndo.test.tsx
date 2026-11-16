import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, api } from "../../../api.js";
import { ToastProvider } from "../../../components/ui/Toast";
import BoardPage from "./BoardPage";
import { CARDS, board } from "./testData";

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
  vi.spyOn(api, "decide").mockResolvedValue({});
});
afterEach(() => vi.restoreAllMocks());

describe("undo", () => {
  it("offers Undo after a shortlist, and the undo endpoint puts the card back in Screened", async () => {
    const user = userEvent.setup();
    renderBoard();
    await screen.findByRole("group", { name: "CV-000001" });
    drop(1, "shortlisted");
    await screen.findByText("CV-000001 moved from Screened to Shortlisted");
    await user.click(screen.getByRole("button", { name: "Undo" }));
    expect(api.decide).toHaveBeenLastCalledWith(1, "undo", undefined);
    await waitFor(() => expect(inLane("screened", "CV-000001")).toBeInTheDocument());
    expect(inLane("shortlisted", "CV-000001")).not.toBeInTheDocument();
  });

  it("offers no Undo on the toast of an undo", async () => {
    renderBoard();
    await screen.findByRole("group", { name: "CV-000003" });
    drop(3, "screened");
    expect(await screen.findByText("CV-000003 moved from Shortlisted to Screened")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Undo" })).not.toBeInTheDocument();
  });

  it("undoes a rejection with the undo_reject endpoint, which asks for its reason again", async () => {
    const user = userEvent.setup();
    renderBoard();
    await screen.findByRole("group", { name: "CV-000002" });
    drop(2, "rejected");
    const first = await screen.findByRole("dialog");
    await user.type(within(first).getByRole("textbox", { name: "Reason" }), "Not enough depth in the portfolio.");
    await user.click(within(first).getByRole("button", { name: "Reject" }));
    await screen.findByText("CV-000002 moved from Screened to Rejected");

    await user.click(screen.getByRole("button", { name: "Undo" }));
    const second = await screen.findByRole("dialog", { name: "Reopen CV-000002" });
    expect(api.decide).toHaveBeenCalledTimes(1);
    await user.type(within(second).getByRole("textbox", { name: "Reason" }), "Reopened after a second look.");
    await user.click(within(second).getByRole("button", { name: "Reopen" }));
    await waitFor(() => expect(api.decide).toHaveBeenLastCalledWith(2, "undo_reject", "Reopened after a second look."));
    await waitFor(() => expect(inLane("screened", "CV-000002")).toBeInTheDocument());
  });

  it("shows the server's message and leaves the card where it is when the undo is refused", async () => {
    const user = userEvent.setup();
    renderBoard();
    await screen.findByRole("group", { name: "CV-000001" });
    drop(1, "shortlisted");
    await screen.findByText("CV-000001 moved from Screened to Shortlisted");
    vi.spyOn(api, "decide").mockRejectedValue(new ApiError("Application 1 is 'interview_scheduled'", 409));
    await user.click(screen.getByRole("button", { name: "Undo" }));
    expect(await screen.findByText("CV-000001 was not moved: Application 1 is 'interview_scheduled'")).toBeInTheDocument();
    expect(inLane("shortlisted", "CV-000001")).toBeInTheDocument();
  });
});

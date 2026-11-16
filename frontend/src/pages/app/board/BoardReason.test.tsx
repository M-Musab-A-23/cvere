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
const REASON = "The portfolio did not show the required depth.";

beforeEach(() => {
  vi.spyOn(api, "board").mockResolvedValue(board(CARDS));
  vi.spyOn(api, "jobs").mockResolvedValue([]);
  vi.spyOn(api, "decide").mockResolvedValue({});
});
afterEach(() => vi.restoreAllMocks());

describe("rejecting", () => {
  it("opens the reason dialog before anything is sent, with the card still in its lane", async () => {
    renderBoard();
    await screen.findByRole("group", { name: "CV-000002" });
    drop(2, "rejected");
    const dialog = await screen.findByRole("dialog", { name: "Reject CV-000002" });
    expect(within(dialog).getByRole("textbox", { name: "Reason" })).toBeInTheDocument();
    expect(api.decide).not.toHaveBeenCalled();
    expect(inLane("screened", "CV-000002")).toBeInTheDocument();
  });

  it("blocks an empty or too short reason: Confirm stays disabled", async () => {
    const user = userEvent.setup();
    renderBoard();
    await screen.findByRole("group", { name: "CV-000002" });
    drop(2, "rejected");
    const dialog = await screen.findByRole("dialog");
    const confirm = within(dialog).getByRole("button", { name: "Reject" });
    expect(confirm).toBeDisabled();
    await user.type(within(dialog).getByRole("textbox", { name: "Reason" }), "too short");
    expect(confirm).toBeDisabled();
    await user.type(within(dialog).getByRole("textbox", { name: "Reason" }), "   ");
    expect(confirm).toBeDisabled();
    await user.click(confirm);
    expect(api.decide).not.toHaveBeenCalled();
  });

  it("sends the reason with the decision on Confirm and moves the card", async () => {
    const user = userEvent.setup();
    renderBoard();
    await screen.findByRole("group", { name: "CV-000002" });
    drop(2, "rejected");
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByRole("textbox", { name: "Reason" }), `  ${REASON}  `);
    await user.click(within(dialog).getByRole("button", { name: "Reject" }));
    await waitFor(() => expect(api.decide).toHaveBeenCalledWith(2, "reject", REASON));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(inLane("rejected", "CV-000002")).toBeInTheDocument();
    expect(inLane("screened", "CV-000002")).not.toBeInTheDocument();
    expect(await screen.findByText("CV-000002 moved from Screened to Rejected")).toBeInTheDocument();
  });

  it("keeps the card where it was when the dialog is cancelled", async () => {
    const user = userEvent.setup();
    renderBoard();
    await screen.findByRole("group", { name: "CV-000002" });
    drop(2, "rejected");
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(api.decide).not.toHaveBeenCalled();
    expect(inLane("screened", "CV-000002")).toBeInTheDocument();
  });

  it("keeps the card where it was when the dialog is closed with Escape", async () => {
    const user = userEvent.setup();
    renderBoard();
    await screen.findByRole("group", { name: "CV-000002" });
    drop(2, "rejected");
    await screen.findByRole("dialog");
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(api.decide).not.toHaveBeenCalled();
    expect(inLane("screened", "CV-000002")).toBeInTheDocument();
  });

  it("warns when rejecting a candidate the system suggested", async () => {
    renderBoard();
    await screen.findByRole("group", { name: "CV-000001" });
    drop(1, "rejected");
    expect(await screen.findByText(/suggested shortlisting CV-000001/)).toBeInTheDocument();
  });

  it("puts the card back, keeps the dialog open and shows the server's message when the server refuses", async () => {
    vi.spyOn(api, "decide").mockRejectedValue(new ApiError("A reason of at least 10 characters is required", 422));
    const user = userEvent.setup();
    renderBoard();
    await screen.findByRole("group", { name: "CV-000002" });
    drop(2, "rejected");
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByRole("textbox", { name: "Reason" }), REASON);
    await user.click(within(dialog).getByRole("button", { name: "Reject" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("A reason of at least 10 characters is required");
    expect(inLane("screened", "CV-000002")).toBeInTheDocument();
    expect(inLane("rejected", "CV-000002")).not.toBeInTheDocument();
  });
});

describe("other moves that need a reason", () => {
  it("asks for a reason to shortlist a candidate the system did not suggest", async () => {
    const user = userEvent.setup();
    renderBoard();
    await screen.findByRole("group", { name: "CV-000002" });
    drop(2, "shortlisted");
    const dialog = await screen.findByRole("dialog", { name: "Shortlist CV-000002" });
    expect(within(dialog).getByText(/did not suggest CV-000002/)).toBeInTheDocument();
    await user.type(within(dialog).getByRole("textbox", { name: "Reason" }), REASON);
    await user.click(within(dialog).getByRole("button", { name: "Shortlist" }));
    await waitFor(() => expect(api.decide).toHaveBeenCalledWith(2, "shortlist", REASON));
  });

  it("always asks for a reason to reopen a rejected candidate", async () => {
    renderBoard();
    await screen.findByRole("group", { name: "CV-000004" });
    drop(4, "screened");
    expect(await screen.findByRole("dialog", { name: "Reopen CV-000004" })).toBeInTheDocument();
    expect(api.decide).not.toHaveBeenCalled();
  });

  it("does not ask for a reason to undo a shortlist", async () => {
    renderBoard();
    await screen.findByRole("group", { name: "CV-000003" });
    drop(3, "screened");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(api.decide).toHaveBeenCalledWith(3, "undo", undefined);
  });
});

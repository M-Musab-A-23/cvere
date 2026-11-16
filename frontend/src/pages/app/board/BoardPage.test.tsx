import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../../../api.js";
import { ToastProvider } from "../../../components/ui/Toast";
import BoardPage from "./BoardPage";
import type { BoardData } from "./types";
import { CARDS, COLUMNS, board, card } from "./testData";

const boardMock = () => api.board as unknown as ReturnType<typeof vi.fn>;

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

describe("BoardPage loading", () => {
  it("shows the skeleton first, then the board", async () => {
    let resolve: (data: BoardData) => void = () => {};
    boardMock().mockReturnValue(new Promise<BoardData>((r) => (resolve = r)));
    renderBoard();
    expect(screen.getByRole("status", { name: "Loading the board" })).toBeInTheDocument();
    resolve(board(CARDS));
    expect(await screen.findByRole("heading", { level: 1, name: "Lecturer" })).toBeInTheDocument();
    expect(screen.queryByRole("status", { name: "Loading the board" })).not.toBeInTheDocument();
  });

  it("shows the error with Try again, and the skeleton at once while it asks again", async () => {
    let resolve: (data: BoardData) => void = () => {};
    boardMock()
      .mockRejectedValueOnce(new Error("Server is down"))
      .mockReturnValueOnce(new Promise<BoardData>((r) => (resolve = r)));
    renderBoard();
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Server is down");
    await userEvent.setup().click(within(alert).getByRole("button", { name: "Try again" }));
    expect(screen.getByRole("status", { name: "Loading the board" })).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    resolve(board(CARDS));
    expect(await screen.findByRole("heading", { level: 1, name: "Lecturer" })).toBeInTheDocument();
  });

  it("asks the server for the job in the URL", async () => {
    renderBoard();
    await screen.findByRole("heading", { level: 1 });
    expect(api.board).toHaveBeenCalledWith("3");
  });
});

describe("BoardPage lanes", () => {
  it("shows the lanes in the order and with the names the server gives", async () => {
    boardMock().mockResolvedValue({ ...board(CARDS), columns: [...COLUMNS].reverse().map((c) => ({ ...c, label: `${c.label} lane` })) });
    renderBoard();
    await screen.findByRole("heading", { level: 1 });
    expect(screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent)).toEqual([
      "Decision lane",
      "Interview lane",
      "Rejected lane",
      "Shortlisted lane",
      "Screened lane",
      "Applied lane",
    ]);
  });

  it("puts every card in the lane of its stage, with the stage detail of Interview and Decision", async () => {
    boardMock().mockResolvedValue(
      board([...CARDS, card(7, { stage: "interview_scheduled" }), card(8, { stage: "interviewed" }), card(9, { stage: "offered" })])
    );
    renderBoard();
    await screen.findByRole("group", { name: "CV-000001" });
    expect(inLane("screened", "CV-000001")).toBeInTheDocument();
    expect(inLane("shortlisted", "CV-000003")).toBeInTheDocument();
    expect(inLane("rejected", "CV-000004")).toBeInTheDocument();
    expect(inLane("applied", "CV-000005")).toBeInTheDocument();
    expect(within(inLane("interview", "CV-000007")!).getByText("Scheduled")).toBeInTheDocument();
    expect(within(inLane("interview", "CV-000008")!).getByText("Interviewed")).toBeInTheDocument();
    expect(within(inLane("decision", "CV-000009")!).getByText("Offered")).toBeInTheDocument();
  });

  it("shows an empty lane state where a lane has no cards", async () => {
    renderBoard();
    await screen.findByRole("group", { name: "CV-000001" });
    expect(within(lane("interview")).getByText("No candidates here")).toBeInTheDocument();
  });

  it("keeps the lanes in a region that scrolls on its own and can take focus", async () => {
    renderBoard();
    const region = await screen.findByRole("region", { name: "Pipeline lanes" });
    expect(region).toHaveClass("overflow-x-auto");
    // Positioned, so the screen-reader-only counts inside the lanes are clipped here and do not widen the panel.
    expect(region).toHaveClass("relative");
    expect(region).toHaveAttribute("tabindex", "0");
  });

  it("shows an empty state instead of the lanes for a job with no applications", async () => {
    boardMock().mockResolvedValue(board([]));
    renderBoard();
    expect(await screen.findByRole("heading", { name: "No applications yet" })).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Pipeline lanes" })).not.toBeInTheDocument();
  });

  it("opens the candidate page from a card, and shows the code, never a name", async () => {
    renderBoard();
    const card1 = await screen.findByRole("group", { name: "CV-000001" });
    expect(within(card1).getByRole("link", { name: "CV-000001" })).toHaveAttribute("href", "/app/applications/1");
  });
});

describe("the search filter", () => {
  it("filters cards by candidate code on the client, without asking the server again", async () => {
    const user = userEvent.setup();
    renderBoard();
    await screen.findByRole("group", { name: "CV-000001" });
    await user.type(screen.getByRole("searchbox", { name: "Search candidates by code or gap" }), "000004");
    expect(screen.queryByRole("group", { name: "CV-000001" })).not.toBeInTheDocument();
    expect(screen.getByRole("group", { name: "CV-000004" })).toBeInTheDocument();
    expect(api.board).toHaveBeenCalledTimes(1);
  });

  it("filters cards by gap text", async () => {
    const user = userEvent.setup();
    renderBoard();
    await screen.findByRole("group", { name: "CV-000001" });
    await user.type(screen.getByRole("searchbox", { name: "Search candidates by code or gap" }), "python");
    expect(screen.getAllByRole("group", { name: /^CV-/ })).toHaveLength(1);
    expect(screen.getByRole("group", { name: "CV-000004" })).toBeInTheDocument();
  });

  it("says a lane has no match while a filter hides its cards, and clears with the button", async () => {
    const user = userEvent.setup();
    renderBoard();
    await screen.findByRole("group", { name: "CV-000001" });
    await user.type(screen.getByRole("searchbox", { name: "Search candidates by code or gap" }), "000004");
    expect(within(lane("screened")).getByText("No candidates match")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Clear filters" }));
    expect(screen.getByRole("group", { name: "CV-000001" })).toBeInTheDocument();
  });

  it("filters by tier, flag and suggestion", async () => {
    const user = userEvent.setup();
    renderBoard();
    await screen.findByRole("group", { name: "CV-000001" });
    await user.click(screen.getByRole("radio", { name: "Suggested" }));
    expect(screen.queryByRole("group", { name: "CV-000002" })).not.toBeInTheDocument();
    expect(screen.getByRole("group", { name: "CV-000003" })).toBeInTheDocument();
    await user.click(screen.getByRole("radio", { name: "All" }));
    await user.selectOptions(screen.getByRole("combobox", { name: "Flag" }), "Must-have gap");
    expect(screen.getAllByRole("group", { name: /^CV-/ })).toHaveLength(1);
  });
});

import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, api } from "../../../api.js";
import Board from "./Board.jsx";
import { applyFilters, moveFor, needsReason, validTargets } from "./helpers.js";

// Dragging with a real pointer cannot be done in jsdom (nothing has a size), so the tests keep
// the props the board hands to DndContext and call its drag handlers the way the library would.
const dnd = vi.hoisted(() => ({ props: null }));
vi.mock("@dnd-kit/core", async (original) => {
  const actual = await original();
  return {
    ...actual,
    DndContext: (props) => {
      dnd.props = props;
      return <actual.DndContext {...props} />;
    },
  };
});

const COLUMNS = [
  { key: "applied", label: "Applied", stages: ["applied"], disabled: false },
  { key: "screened", label: "Screened", stages: ["screened"], disabled: false },
  { key: "shortlisted", label: "Shortlisted", stages: ["shortlisted"], disabled: false },
  { key: "rejected", label: "Rejected", stages: ["rejected"], disabled: false },
  {
    key: "interview",
    label: "Interview",
    stages: ["interview_scheduled", "interviewed"],
    disabled: false,
    droppable: false,
    sub_labels: { interview_scheduled: "Scheduled", interviewed: "Interviewed" },
    note: "Candidates move here when they book an interview",
  },
  {
    key: "decision",
    label: "Decision",
    stages: ["decision_pending", "offered", "hired", "offer_declined", "on_hold"],
    disabled: false,
    droppable: false,
    sub_labels: {
      decision_pending: "Pending approval",
      offered: "Offered",
      hired: "Hired",
      offer_declined: "Declined",
      on_hold: "On hold",
    },
    note: "Candidates move here when a decision is recorded",
  },
];
const MOVES = [
  { decision: "shortlist", from: "screened", to: "shortlisted", always_needs_reason: false },
  { decision: "reject", from: "screened", to: "rejected", always_needs_reason: false },
  { decision: "undo", from: "shortlisted", to: "screened", always_needs_reason: false },
  { decision: "undo_reject", from: "rejected", to: "screened", always_needs_reason: true },
];

function card(id, overrides = {}) {
  return {
    application_id: id,
    label: `CV-${String(id).padStart(6, "0")}`,
    stage: "screened",
    tier: "possible_match",
    rank: id,
    fit_adjusted: 60 + id,
    coverage: 0.8,
    flags: [],
    suggested: false,
    note_count: 0,
    assessment_status: "done",
    ...overrides,
  };
}

function board(cards) {
  return { job: { id: 3, title: "Lecturer", status: "open" }, snapshot_id: 1, columns: COLUMNS, moves: MOVES, min_reason: 10, cards };
}

const CARDS = [
  card(1, { tier: "strong_match", suggested: true, flags: ["ownership_check"], note_count: 2 }),
  card(2),
  card(3, { stage: "shortlisted", tier: "strong_match", suggested: true }),
  card(4, { stage: "rejected", tier: "unlikely_match", flags: ["must_have_gap"] }),
  card(5, { stage: "applied", tier: null, fit_adjusted: null, coverage: null, rank: null }),
];

function renderBoard() {
  return render(
    <MemoryRouter initialEntries={["/recruiter/jobs/3/board"]}>
      <Routes>
        <Route path="/recruiter/jobs/:jobId/board" element={<Board />} />
      </Routes>
    </MemoryRouter>
  );
}

const column = (key) => screen.getByTestId(`column-${key}`);
const inColumn = (key, label) => within(column(key)).queryByRole("group", { name: label });

beforeEach(() => vi.spyOn(api, "board").mockResolvedValue(board(CARDS)));
afterEach(() => vi.restoreAllMocks());

describe("rules", () => {
  it("allows exactly the moves the server lists", () => {
    const screened = card(1);
    expect(moveFor(MOVES, screened, "shortlisted").decision).toBe("shortlist");
    expect(moveFor(MOVES, screened, "applied")).toBeUndefined();
    expect(moveFor(MOVES, card(3, { stage: "shortlisted" }), "rejected")).toBeUndefined();
    expect(validTargets(MOVES, COLUMNS, screened)).toEqual(["shortlisted", "rejected"]);
    expect(validTargets(MOVES, COLUMNS, card(5, { stage: "applied" }))).toEqual([]);
  });

  it("asks for a reason when a move disagrees with the suggestion, and for undoing a rejection", () => {
    const shortlist = MOVES[0];
    const reject = MOVES[1];
    expect(needsReason(shortlist, card(1, { suggested: true }))).toBe(false);
    expect(needsReason(shortlist, card(1, { suggested: false }))).toBe(true);
    expect(needsReason(reject, card(1, { suggested: true }))).toBe(true);
    expect(needsReason(reject, card(1, { suggested: false }))).toBe(false);
    expect(needsReason(MOVES[3], card(4, { stage: "rejected" }))).toBe(true);
  });

  it("filters by tier, flag, suggestion and label", () => {
    const base = { tier: "", flag: "", suggestedOnly: false, search: "" };
    expect(applyFilters(CARDS, { ...base, tier: "strong_match" }).map((c) => c.application_id)).toEqual([1, 3]);
    expect(applyFilters(CARDS, { ...base, flag: "must_have_gap" }).map((c) => c.application_id)).toEqual([4]);
    expect(applyFilters(CARDS, { ...base, suggestedOnly: true }).map((c) => c.application_id)).toEqual([1, 3]);
    expect(applyFilters(CARDS, { ...base, search: "cv-000002" }).map((c) => c.application_id)).toEqual([2]);
  });
});

describe("Board", () => {
  it("shows all the columns, none disabled, and a card in each stage's column", async () => {
    renderBoard();
    await screen.findByRole("heading", { name: "Lecturer" });
    expect(screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent)).toEqual([
      "Applied",
      "Screened",
      "Shortlisted",
      "Rejected",
      "Interview",
      "Decision",
    ]);
    expect(column("decision")).not.toHaveAttribute("aria-disabled");
    expect(inColumn("screened", "CV-000001")).toBeInTheDocument();
    expect(inColumn("shortlisted", "CV-000003")).toBeInTheDocument();
    expect(inColumn("rejected", "CV-000004")).toBeInTheDocument();
    expect(inColumn("applied", "CV-000005")).toBeInTheDocument();
  });

  it("shows the blinded label, tier, fit, coverage, flags, suggestion and note count on a card", async () => {
    renderBoard();
    const first = await screen.findByRole("group", { name: "CV-000001" });
    expect(within(first).getByRole("link", { name: "CV-000001" })).toHaveAttribute(
      "href",
      "/recruiter/applications/1"
    );
    expect(within(first).getByText("Strong match")).toBeInTheDocument();
    expect(within(first).getByText("Suggested")).toBeInTheDocument();
    expect(within(first).getByLabelText("Ownership check")).toBeInTheDocument();
    expect(within(first).getByText("61")).toBeInTheDocument();
    expect(within(first).getByText("80%")).toBeInTheDocument();
    expect(within(first).getByLabelText("2 notes")).toBeInTheDocument();
    expect(within(screen.getByRole("group", { name: "CV-000005" })).getByText("Not assessed")).toBeInTheDocument();
  });

  it("filters the cards", async () => {
    const user = userEvent.setup();
    renderBoard();
    await screen.findByRole("group", { name: "CV-000001" });
    await user.type(screen.getByLabelText("Search"), "000004");
    expect(screen.queryByRole("group", { name: "CV-000001" })).not.toBeInTheDocument();
    expect(screen.getByRole("group", { name: "CV-000004" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Clear filters" }));
    await user.click(screen.getByLabelText("Suggested only"));
    expect(screen.queryByRole("group", { name: "CV-000002" })).not.toBeInTheDocument();
    expect(screen.getByRole("group", { name: "CV-000003" })).toBeInTheDocument();
    await user.click(screen.getByLabelText("Suggested only"));
    await user.selectOptions(screen.getByLabelText("Flag"), "must_have_gap");
    expect(screen.getAllByRole("group")).toHaveLength(1);
  });

  describe("dragging", () => {
    it("marks the columns the card cannot go to as refused while it is dragged", async () => {
      renderBoard();
      await screen.findByRole("group", { name: "CV-000001" });
      act(() => dnd.props.onDragStart({ active: { id: 1 } }));
      expect(column("shortlisted")).not.toHaveAttribute("aria-disabled");
      expect(column("rejected")).not.toHaveAttribute("aria-disabled");
      expect(column("applied")).toHaveAttribute("aria-disabled", "true");
      expect(column("interview")).toHaveAttribute("aria-disabled", "true");
      expect(within(column("applied")).getByText("Not allowed from here")).toBeInTheDocument();
      act(() => dnd.props.onDragCancel());
      expect(column("applied")).not.toHaveAttribute("aria-disabled");
    });

    it("moves a card at once and tells the server", async () => {
      let finish;
      vi.spyOn(api, "decide").mockReturnValue(new Promise((resolve) => (finish = resolve)));
      renderBoard();
      await screen.findByRole("group", { name: "CV-000001" });
      act(() => dnd.props.onDragStart({ active: { id: 1 } }));
      act(() => dnd.props.onDragEnd({ active: { id: 1 }, over: { id: "shortlisted" } }));
      // optimistic: the card is in the new column before the server answered
      expect(inColumn("shortlisted", "CV-000001")).toBeInTheDocument();
      expect(inColumn("screened", "CV-000001")).not.toBeInTheDocument();
      expect(api.decide).toHaveBeenCalledWith(1, "shortlist", undefined);
      await act(async () => finish({}));
      expect(await screen.findByText(/CV-000001 moved to Shortlisted/)).toBeInTheDocument();
    });

    it("puts the card back and shows the error when the server refuses", async () => {
      vi.spyOn(api, "decide").mockRejectedValue(new ApiError("Application 1 is 'rejected'", 409));
      renderBoard();
      await screen.findByRole("group", { name: "CV-000001" });
      act(() => dnd.props.onDragEnd({ active: { id: 1 }, over: { id: "shortlisted" } }));
      expect(await screen.findByRole("alert")).toHaveTextContent("CV-000001 was not moved: Application 1 is 'rejected'");
      expect(inColumn("screened", "CV-000001")).toBeInTheDocument();
      expect(inColumn("shortlisted", "CV-000001")).not.toBeInTheDocument();
    });

    it("ignores a drop on a column the API has no move for", async () => {
      vi.spyOn(api, "decide").mockResolvedValue({});
      renderBoard();
      await screen.findByRole("group", { name: "CV-000001" });
      act(() => dnd.props.onDragEnd({ active: { id: 1 }, over: { id: "applied" } }));
      act(() => dnd.props.onDragEnd({ active: { id: 1 }, over: { id: "interview" } }));
      act(() => dnd.props.onDragEnd({ active: { id: 3 }, over: { id: "rejected" } }));
      act(() => dnd.props.onDragEnd({ active: { id: 1 }, over: null }));
      expect(api.decide).not.toHaveBeenCalled();
      expect(inColumn("screened", "CV-000001")).toBeInTheDocument();
    });

    it("asks for a reason first when the move disagrees with the suggestion", async () => {
      vi.spyOn(api, "decide").mockResolvedValue({});
      const user = userEvent.setup();
      renderBoard();
      await screen.findByRole("group", { name: "CV-000002" });
      // CV-000002 was not suggested, so shortlisting it goes against the system
      act(() => dnd.props.onDragEnd({ active: { id: 2 }, over: { id: "shortlisted" } }));
      const dialog = await screen.findByRole("dialog");
      expect(within(dialog).getByText(/did not suggest CV-000002/)).toBeInTheDocument();
      expect(api.decide).not.toHaveBeenCalled();
      expect(inColumn("screened", "CV-000002")).toBeInTheDocument();

      await user.type(within(dialog).getByLabelText(/Reason/), "short");
      await user.click(within(dialog).getByRole("button", { name: "Confirm" }));
      expect(api.decide).not.toHaveBeenCalled();
      await user.type(within(dialog).getByLabelText(/Reason/), " but now a real reason");
      await user.click(within(dialog).getByRole("button", { name: "Confirm" }));
      await waitFor(() => expect(api.decide).toHaveBeenCalledWith(2, "shortlist", "short but now a real reason"));
      await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
      expect(inColumn("shortlisted", "CV-000002")).toBeInTheDocument();
    });

    it("leaves the card where it was when the reason dialog is cancelled", async () => {
      vi.spyOn(api, "decide").mockResolvedValue({});
      const user = userEvent.setup();
      renderBoard();
      await screen.findByRole("group", { name: "CV-000001" });
      // CV-000001 was suggested, so rejecting it needs a reason
      act(() => dnd.props.onDragEnd({ active: { id: 1 }, over: { id: "rejected" } }));
      await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Cancel" }));
      expect(api.decide).not.toHaveBeenCalled();
      expect(inColumn("screened", "CV-000001")).toBeInTheDocument();
    });

    it("always asks for a reason to reopen a rejected candidate", async () => {
      renderBoard();
      await screen.findByRole("group", { name: "CV-000004" });
      act(() => dnd.props.onDragEnd({ active: { id: 4 }, over: { id: "screened" } }));
      expect(within(await screen.findByRole("dialog")).getByText(/needs a reason/)).toBeInTheDocument();
    });
  });

  describe("the Move to menu", () => {
    it("moves a card from the keyboard-reachable menu", async () => {
      vi.spyOn(api, "decide").mockResolvedValue({});
      const user = userEvent.setup();
      renderBoard();
      const menu = await screen.findByRole("combobox", { name: "Move CV-000001" });
      const options = within(menu).getAllByRole("option");
      expect(options.map((o) => o.textContent)).toEqual(["Move to…", "Applied", "Screened", "Shortlisted", "Rejected"]);
      expect(options.filter((o) => o.disabled).map((o) => o.textContent)).toEqual(["Applied", "Screened"]);
      await user.selectOptions(menu, "Shortlisted");
      expect(api.decide).toHaveBeenCalledWith(1, "shortlist", undefined);
      expect(inColumn("shortlisted", "CV-000001")).toBeInTheDocument();
    });

    it("opens the reason dialog from the menu when the move disagrees", async () => {
      const user = userEvent.setup();
      renderBoard();
      await user.selectOptions(await screen.findByRole("combobox", { name: "Move CV-000002" }), "Shortlisted");
      expect(await screen.findByRole("dialog")).toBeInTheDocument();
    });

    it("rolls back a menu move the server refuses", async () => {
      vi.spyOn(api, "decide").mockRejectedValue(new ApiError("No", 409));
      const user = userEvent.setup();
      renderBoard();
      await user.selectOptions(await screen.findByRole("combobox", { name: "Move CV-000001" }), "Shortlisted");
      expect(await screen.findByRole("alert")).toHaveTextContent("was not moved: No");
      expect(inColumn("screened", "CV-000001")).toBeInTheDocument();
    });

    it("offers no menu on a card that cannot move", async () => {
      renderBoard();
      await screen.findByRole("group", { name: "CV-000005" });
      expect(screen.queryByRole("combobox", { name: "Move CV-000005" })).not.toBeInTheDocument();
    });
  });
});

describe("Consider, with gaps", () => {
  it("lists gap candidates below the columns with the gap named", async () => {
    api.board.mockResolvedValue(board([...CARDS, card(6, { consider_with_gaps: true, gaps: ["Python"], flags: ["must_have_gap"] })]));
    renderBoard();
    const group = await screen.findByRole("region", { name: "Consider, with gaps" });
    expect(within(group).getByRole("link", { name: "CV-000006" })).toBeInTheDocument();
    expect(within(group).getByText("Must-have gap: Python")).toBeInTheDocument();
  });
});

describe("the Decision column", () => {
  const decided = [
    ...CARDS,
    card(9, { stage: "decision_pending" }),
    card(10, { stage: "offered" }),
    card(11, { stage: "hired" }),
    card(12, { stage: "offer_declined" }),
    card(13, { stage: "on_hold" }),
  ];

  it("is open and labels each card with where the decision stands", async () => {
    api.board.mockResolvedValue(board(decided));
    renderBoard();
    await screen.findByRole("group", { name: "CV-000009" });
    const expected = {
      9: "Pending approval",
      10: "Offered",
      11: "Hired",
      12: "Declined",
      13: "On hold",
    };
    for (const [id, text] of Object.entries(expected)) {
      const name = `CV-${String(id).padStart(6, "0")}`;
      expect(within(inColumn("decision", name)).getByText(text)).toBeInTheDocument();
    }
    expect(column("decision")).not.toHaveAttribute("aria-disabled");
    expect(within(column("decision")).getByText("Candidates move here when a decision is recorded")).toBeInTheDocument();
  });

  it("refuses a drag into it: a decision moves candidates there", async () => {
    api.board.mockResolvedValue(board(decided));
    vi.spyOn(api, "decide");
    renderBoard();
    await screen.findByRole("group", { name: "CV-000003" });
    act(() => dnd.props.onDragStart({ active: { id: 3 } }));
    expect(column("decision")).toHaveAttribute("aria-disabled", "true");
    act(() => dnd.props.onDragEnd({ active: { id: 3 }, over: { id: "decision" } }));
    expect(api.decide).not.toHaveBeenCalled();
    expect(screen.queryAllByRole("option", { name: "Decision" })).toEqual([]);
  });
});

describe("the Interview column", () => {
  const withInterviews = [
    ...CARDS,
    card(7, { stage: "interview_scheduled", tier: "strong_match" }),
    card(8, { stage: "interviewed", tier: "strong_match" }),
  ];

  it("holds scheduled and interviewed candidates with the sub-label on each card", async () => {
    api.board.mockResolvedValue(board(withInterviews));
    renderBoard();
    await screen.findByRole("group", { name: "CV-000007" });
    const scheduled = inColumn("interview", "CV-000007");
    const interviewed = inColumn("interview", "CV-000008");
    expect(scheduled).toBeInTheDocument() && expect(interviewed).toBeInTheDocument();
    expect(within(scheduled).getByText("Scheduled")).toBeInTheDocument();
    expect(within(interviewed).getByText("Interviewed")).toBeInTheDocument();
    expect(within(column("interview")).getByText("Candidates move here when they book an interview")).toBeInTheDocument();
    expect(column("interview")).not.toHaveAttribute("aria-disabled");
  });

  it("refuses a drag into it: a booking moves candidates there", async () => {
    api.board.mockResolvedValue(board(withInterviews));
    vi.spyOn(api, "decide");
    renderBoard();
    await screen.findByRole("group", { name: "CV-000003" });
    act(() => dnd.props.onDragStart({ active: { id: 3 } }));
    expect(column("interview")).toHaveAttribute("aria-disabled", "true");
    act(() => dnd.props.onDragEnd({ active: { id: 3 }, over: { id: "interview" } }));
    expect(api.decide).not.toHaveBeenCalled();
    expect(inColumn("shortlisted", "CV-000003")).toBeInTheDocument();
    expect(screen.queryAllByRole("option", { name: "Interview" })).toEqual([]);
  });
});

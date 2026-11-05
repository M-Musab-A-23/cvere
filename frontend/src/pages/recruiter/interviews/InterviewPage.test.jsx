import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../../../api.js";
import InterviewPage from "./InterviewPage.jsx";
import MyInterviews from "./MyInterviews.jsx";
import ScorecardForm, { emptyScorecard, missing } from "./ScorecardForm.jsx";
import * as auth from "../../../auth/AuthContext.jsx";

const anchors = (name) => [1, 2, 3, 4, 5].map((level) => ({ level, description: `${name} at level ${level}.` }));
const DIMENSIONS = [
  { key: "python", name: "Python", description: "Builds services.", anchors: anchors("Python") },
  { key: "sql", name: "SQL", description: "Designs schemas.", anchors: anchors("SQL") },
];
const BOOKING = { id: 30, stage_id: 2, starts_at: "2026-11-12T10:00:00Z", ends_at: "2026-11-12T11:00:00Z", label: "CV-000009" };

function page(extra = {}) {
  return {
    booking: BOOKING,
    starts_local: "Thu 12 Nov 2026, 15:00 (Asia/Karachi, UTC+05:00)",
    time_zone: "Asia/Karachi",
    label: "CV-000009",
    job_title: "Backend engineer",
    stage: { id: 2, name: "Technical", duration_minutes: 60 },
    dimensions: DIMENSIONS,
    kit: {
      id: 5,
      version: 2,
      status: "ready",
      source: "llm",
      seconds: 30,
      notes: [],
      dimensions: [
        {
          key: "python",
          name: "Python",
          questions: [{ id: "python-q1", text: "How did you test the billing service?", purpose: "probe depth", strong_answer: "Tests in CI." }],
        },
      ],
    },
    kit_status: "ready",
    on_panel: true,
    scorecard: null,
    others_visible: false,
    ...extra,
  };
}

function renderPage() {
  return render(
    <MemoryRouter initialEntries={["/recruiter/interviews/30"]}>
      <Routes>
        <Route path="/recruiter/interviews/:bookingId" element={<InterviewPage />} />
      </Routes>
    </MemoryRouter>
  );
}

afterEach(() => vi.restoreAllMocks());

describe("scorecard rules", () => {
  it("needs a level or not assessed for every dimension and a recommendation", () => {
    const card = emptyScorecard(DIMENSIONS);
    expect(missing(card, DIMENSIONS)).toEqual(["Python", "SQL", "the overall recommendation"]);
    card.ratings.python.level = 4;
    card.ratings.sql.not_assessed = true;
    card.recommendation = "yes";
    expect(missing(card, DIMENSIONS)).toEqual([]);
  });
});

describe("ScorecardForm", () => {
  beforeEach(() => {
    vi.spyOn(api, "saveScorecard").mockResolvedValue({});
  });

  it("shows the anchors inline, saves the draft on its own and submits", async () => {
    vi.spyOn(api, "submitScorecard").mockResolvedValue({ submitted: true, warnings: [] });
    const submitted = vi.fn();
    const user = userEvent.setup();
    render(<ScorecardForm bookingId={30} dimensions={DIMENSIONS} saved={null} kitId={5} onSubmitted={submitted} autosaveDelay={10} />);
    expect(screen.getByText("Python at level 4.")).toBeInTheDocument();
    const submit = screen.getByRole("button", { name: "Submit scorecard" });
    expect(submit).toBeDisabled();
    await user.click(screen.getByRole("radio", { name: "Python level 4" }));
    await waitFor(() => expect(api.saveScorecard).toHaveBeenCalled());
    expect(api.saveScorecard.mock.calls.at(-1)[1].ratings.python).toEqual({ level: 4, not_assessed: false, notes: "" });
    await waitFor(() => expect(screen.getByRole("status", { name: "Save status" })).toHaveTextContent("Saved"));
    await user.click(screen.getByRole("radio", { name: "SQL not assessed" }));
    await user.click(screen.getByRole("radio", { name: "Yes" }));
    expect(submit).toBeEnabled();
    await user.click(submit);
    expect(api.submitScorecard).toHaveBeenCalledWith(30, { confirm: false, kitId: 5 });
    expect(submitted).toHaveBeenCalled();
  });

  it("shows the bias-check warning, lets the interviewer revise or submit anyway", async () => {
    vi.spyOn(api, "submitScorecard")
      .mockResolvedValueOnce({
        submitted: false,
        message: "Your notes or summary mention young. Interview evidence must be about the job. Please revise, or submit anyway; the warning is recorded.",
        warnings: [{ where: "Summary", term: "young", kind: "protected attribute" }],
      })
      .mockResolvedValueOnce({ submitted: true, warnings: [{ term: "young" }] });
    const user = userEvent.setup();
    const saved = { status: "draft", ratings: { python: { level: 3 }, sql: { level: 2 } }, recommendation: "no", summary: "Quite young." };
    render(<ScorecardForm bookingId={30} dimensions={DIMENSIONS} saved={saved} autosaveDelay={10} />);
    await user.click(screen.getByRole("button", { name: "Submit scorecard" }));
    expect(await screen.findByText(/Please revise, or submit anyway/)).toBeInTheDocument();
    expect(screen.getByText(/Summary: “young”/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Submit anyway" }));
    expect(api.submitScorecard).toHaveBeenLastCalledWith(30, { confirm: true, kitId: undefined });
  });

  it("is locked once submitted", () => {
    const saved = { status: "submitted", ratings: { python: { level: 3 }, sql: { level: 2 } }, recommendation: "no", summary: "" };
    render(<ScorecardForm bookingId={30} dimensions={DIMENSIONS} saved={saved} />);
    expect(screen.getByRole("status", { name: "Save status" })).toHaveTextContent("Submitted and locked");
    expect(screen.getByRole("radio", { name: "Python level 3" })).toBeDisabled();
    expect(screen.queryByRole("button", { name: "Submit scorecard" })).not.toBeInTheDocument();
  });
});

describe("InterviewPage", () => {
  it("warns that the kit may be out of date when the candidate was assessed again", async () => {
    const fresh = page();
    vi.spyOn(api, "interview").mockResolvedValue(page({ kit: { ...fresh.kit, stale: true } }));
    renderPage();
    expect(await screen.findByText(/Kit may be out of date, regenerate/)).toBeInTheDocument();
  });

  it("shows no warning for a current kit", async () => {
    vi.spyOn(api, "interview").mockResolvedValue(page());
    renderPage();
    await screen.findByText("How did you test the billing service?");
    expect(screen.queryByText(/Kit may be out of date/)).not.toBeInTheDocument();
  });

  it("shows the reference, the kit and the form side by side, and hides the others' scorecards", async () => {
    vi.spyOn(api, "interview").mockResolvedValue(page());
    vi.spyOn(api, "bookingScorecards");
    renderPage();
    expect(await screen.findByRole("heading", { name: "CV-000009 · Technical" })).toBeInTheDocument();
    expect(screen.getByText("How did you test the billing service?")).toBeInTheDocument();
    expect(screen.getByRole("form", { name: "Scorecard" })).toBeInTheDocument();
    expect(screen.getByText(/stay hidden until you submit your own/)).toBeInTheDocument();
    expect(api.bookingScorecards).not.toHaveBeenCalled();
    expect(screen.getByRole("link", { name: "Calendar file" })).toHaveAttribute("href", "/api/interview-bookings/30/ics");
  });

  it("shows the others' scorecards once the interviewer's own is submitted", async () => {
    vi.spyOn(api, "interview").mockResolvedValue(
      page({
        scorecard: { status: "submitted", ratings: { python: { level: 5 }, sql: { level: 3 } }, recommendation: "yes", summary: "" },
        others_visible: true,
      })
    );
    vi.spyOn(api, "bookingScorecards").mockResolvedValue([
      { id: 1, interviewer: "Omar Ali", recommendation: "no", ratings: { python: { level: 3, notes: "Unsure on tests" } }, summary: "" },
    ]);
    renderPage();
    const others = await screen.findByRole("region", { name: "Submitted scorecards" });
    expect(within(others).getByText(/Omar Ali/)).toBeInTheDocument();
    expect(within(others).getByText("Python: 3 · Unsure on tests")).toBeInTheDocument();
  });
});

describe("MyInterviews", () => {
  it("lists today's interviews first, each linking to the kit and scorecard", async () => {
    vi.spyOn(auth, "useAuth").mockReturnValue({ user: { id: 7, role: "interviewer", full_name: "Ira" } });
    vi.spyOn(api, "jobs").mockResolvedValue([]);
    vi.spyOn(api, "slots").mockResolvedValue({ slots: [] });
    const row = (id, extra) => ({ ...BOOKING, id, stage: "Technical", job_title: "Backend engineer", kit_ready: true, scorecard_status: null, ...extra });
    vi.spyOn(api, "myInterviews").mockResolvedValue({
      time_zone: "Asia/Karachi",
      today: [row(31, { label: "CV-000031" })],
      upcoming: [row(32, { label: "CV-000032", scorecard_status: "draft" })],
      past: [],
    });
    render(
      <MemoryRouter>
        <MyInterviews />
      </MemoryRouter>
    );
    const headings = (await screen.findAllByRole("heading", { level: 2 })).map((h) => h.textContent);
    expect(headings.slice(0, 3)).toEqual(["Today 1", "Upcoming 1", "Past 0"]);
    const today = screen.getByRole("region", { name: /Today/ });
    expect(within(today).getByRole("link", { name: "CV-000031 · Technical" })).toHaveAttribute("href", "/recruiter/interviews/31");
    expect(within(today).getByText("Kit ready")).toBeInTheDocument();
    expect(screen.getByText("Scorecard draft")).toBeInTheDocument();
    await act(async () => {});
  });
});

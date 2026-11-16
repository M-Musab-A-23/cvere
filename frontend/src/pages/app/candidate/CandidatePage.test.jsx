import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, api } from "../../../api.js";
import * as auth from "../../../auth/AuthContext.jsx";
import { ToastProvider } from "../../../components/ui/Toast";
import CandidatePage from "./CandidatePage";

const evidenceItem = (claim_id, verdict, text, extra = {}) => ({
  id: 1,
  claim_id,
  section: "experience",
  text,
  source: "cv",
  verdict,
  confidence: 0.6,
  reason: "Because of the dates.",
  verified_by: "cv_internal",
  notes: [],
  ...extra,
});

const dimensions = [
  {
    dimension_key: "api",
    name: "API development",
    weight: 0.5,
    must_have: true,
    level: 4,
    confidence: 0.65,
    source: "llm",
    rationales: { experience: "Built several APIs." },
    notes: [],
    must_have_gap: false,
    evidence: [evidenceItem("exp-0", "supported", "Worked as Developer at Acme.")],
  },
  {
    dimension_key: "docker",
    name: "Docker",
    weight: 0.3,
    must_have: true,
    level: null,
    confidence: null,
    source: "llm",
    rationales: {},
    notes: [],
    must_have_gap: true,
    evidence: [],
  },
];

const assessment = {
  status: "done",
  error: null,
  rubric_version: 2,
  started_at: "2026-01-01T00:00:00",
  overall_fit: 3.6,
  coverage: 0.8,
  fit_adjusted: 62.4,
  mode: "hybrid",
  flags: [{ type: "must_have_gap", detail: "Must-have 'Docker': insufficient evidence." }],
  notes: [],
  dimensions,
  evidence: [
    evidenceItem("exp-0", "contradicted", "Worked as Developer at Acme."),
    evidenceItem("proj-0", "supported", "Built Shop.", {
      section: "projects",
      verified_by: ["cv_internal", "github_repo"],
      externally_supported: true,
    }),
  ],
};

const MOVES = [
  { decision: "shortlist", from: "screened", to: "shortlisted", always_needs_reason: false },
  { decision: "reject", from: "screened", to: "rejected", always_needs_reason: false },
  { decision: "undo", from: "shortlisted", to: "screened", always_needs_reason: false },
  { decision: "undo_reject", from: "rejected", to: "screened", always_needs_reason: true },
];

function boardCard(id, overrides = {}) {
  return {
    application_id: id,
    label: `CV-${String(id).padStart(6, "0")}`,
    stage: "screened",
    tier: "possible_match",
    rank: id,
    fit_adjusted: 62.4,
    coverage: 0.8,
    flags: [],
    suggested: false,
    note_count: 0,
    ...overrides,
  };
}

function rankItem(id, overrides = {}) {
  return {
    application_id: id,
    rank: id,
    tier: "possible_match",
    fit_adjusted: 62.4,
    coverage: 0.8,
    band: [50, 75],
    suggested: false,
    suggestion_reasons: [],
    flags: [],
    explanation: {
      top_contributors: [{ key: "api", name: "API development", level: 4, weight: 0.5 }],
      separating_dimensions: [{ key: "docker", name: "Docker", level: null, level_above: 3 }],
      must_have_gaps: [],
      contradicted_claims: [],
      ownership_checks: [],
      coverage: 0.8,
    },
    ...overrides,
  };
}

function Where() {
  return <div data-testid="where">{useLocation().pathname + useLocation().search}</div>;
}

function renderPage(role = "recruiter", path = "/app/candidates/7") {
  vi.spyOn(auth, "useAuth").mockReturnValue({ user: { id: 1, role, full_name: "Sara Khan" } });
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route
          path="/app/candidates/:applicationId"
          element={
            <ToastProvider>
              <CandidatePage />
              <Where />
            </ToastProvider>
          }
        />
      </Routes>
    </MemoryRouter>
  );
}

beforeEach(() => {
  vi.spyOn(api, "application").mockResolvedValue({ id: 7, job_id: 1, parse_status: "parsed", stage: "screened" });
  vi.spyOn(api, "assessment").mockResolvedValue(assessment);
  vi.spyOn(api, "job").mockResolvedValue({ id: 1, title: "Lecturer in Computing" });
  vi.spyOn(api, "board").mockResolvedValue({
    job: { id: 1 },
    moves: MOVES,
    cards: [boardCard(6), boardCard(7, { suggested: true }), boardCard(8)],
  });
  vi.spyOn(api, "ranking").mockResolvedValue({ candidates: [rankItem(6), rankItem(7), rankItem(8)] });
  vi.spyOn(api, "verification").mockResolvedValue({
    status: "done",
    mode: "online",
    counts: { checks: 4, supported: 3, partly_supported: 0, contradicted: 1, unverifiable: 0, externally_supported: 2 },
    claims: [],
    requests: [],
  });
  vi.spyOn(api, "notes").mockResolvedValue([]);
  vi.spyOn(api, "timeline").mockResolvedValue([]);
});
afterEach(() => vi.restoreAllMocks());

describe("header", () => {
  it("shows the blinded label, the job, the place in the ranking, the stage and the tier", async () => {
    renderPage();
    expect(await screen.findByRole("heading", { name: "CV-000007" })).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: "Lecturer in Computing" })).toHaveAttribute("href", "/app/jobs/1/board");
    expect(await screen.findByText("Ranking · 2 of 3")).toBeInTheDocument();
    const title = within(screen.getByRole("heading", { level: 1 }).parentElement);
    expect(title.getByText("Screened")).toBeInTheDocument();
    expect(title.getByText("Possible match")).toBeInTheDocument();
    expect(title.getByText("Suggested")).toBeInTheDocument();
    expect(screen.getByText("Identity hidden")).toBeInTheDocument();
  });

  it("hides the identity until asked, and the request is recorded by the server", async () => {
    const reveal = vi.spyOn(api, "revealIdentity").mockResolvedValue({ name: "Jane Doe", email: "jane@example.com", phone: null });
    const user = userEvent.setup();
    renderPage();
    expect(await screen.findByRole("heading", { name: "CV-000007" })).toBeInTheDocument();
    expect(screen.queryByText(/Jane Doe/)).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Show identity" }));
    expect(await screen.findByRole("heading", { name: "Jane Doe" })).toBeInTheDocument();
    expect(reveal).toHaveBeenCalledWith("7");
    await user.click(screen.getByRole("button", { name: "Hide identity" }));
    expect(screen.getByRole("heading", { name: "CV-000007" })).toBeInTheDocument();
  });

  it("starts a re-assessment from the button", async () => {
    const assess = vi.spyOn(api, "assess").mockResolvedValue({ status: "pending" });
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: "Re-assess" }));
    await waitFor(() => expect(assess).toHaveBeenCalledWith("7"));
  });

  it("shows progress and elapsed time while an assessment is running", async () => {
    api.assessment.mockResolvedValue({
      ...assessment,
      status: "running",
      started_at: new Date(Date.now() - 65000).toISOString().replace("Z", ""),
    });
    renderPage();
    expect(await screen.findByText(/Assessment running/)).toBeInTheDocument();
    expect(screen.getByTestId("elapsed").textContent).toMatch(/1:0\d|1:1\d/);
    expect(screen.getByRole("button", { name: "Re-assess" })).toBeDisabled();
  });
});

describe("tabs", () => {
  it("has Overview, Assessment, Verification, CV, Interviews, Notes and Timeline", async () => {
    renderPage();
    await screen.findByRole("heading", { name: "CV-000007" });
    expect(screen.getAllByRole("tab").map((t) => t.textContent)).toEqual([
      "Overview",
      "Assessment",
      "Verification",
      "CV",
      "Interviews",
      "Decision",
      "Notes",
      "Timeline",
    ]);
    expect(screen.getByRole("tab", { name: "Overview" })).toHaveAttribute("aria-selected", "true");
  });

  it("Overview: the summary, the flags, the top contributors, the gaps and the check counts", async () => {
    renderPage();
    expect(await screen.findByTestId("fit-adjusted")).toHaveTextContent("62 / 100");
    expect(screen.getByTestId("mode")).toHaveTextContent("Hybrid");
    expect(screen.getByText("80%")).toBeInTheDocument();
    expect(screen.getByText(/1 flag for review/)).toBeInTheDocument();
    const contributors = screen.getByRole("region", { name: "Top contributors and gaps" });
    expect(within(contributors).getByText("API development")).toBeInTheDocument();
    expect(within(contributors).getByText("Level 4 of 5 · weight 50%")).toBeInTheDocument();
    expect(within(contributors).getByText("Must-have gap")).toBeInTheDocument();
    expect(await screen.findByTestId("verification-overview")).toHaveTextContent("4 checks: 3 supported");
    expect(screen.getByTestId("verification-overview")).toHaveTextContent("1 contradicted");
    expect(screen.getByRole("link", { name: "Open verification" })).toHaveAttribute("href", "/app/candidates/7?tab=verification");
  });

  it("copes with an older assessment that has no adjusted fit or mode", async () => {
    api.assessment.mockResolvedValue({ ...assessment, fit_adjusted: null, mode: null });
    renderPage();
    expect(await screen.findByTestId("fit-adjusted")).toHaveTextContent("–");
    expect(screen.getByTestId("mode")).toHaveTextContent("–");
  });

  it("Assessment: the rubric scores, the ranking and a dimension's evidence on demand", async () => {
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("tab", { name: "Assessment" }));
    const rubric = screen.getByRole("region", { name: "Rubric scores" });
    expect(within(rubric).getByRole("button", { name: /API development/ })).toBeInTheDocument();
    expect(within(rubric).getByText("Insufficient evidence")).toBeInTheDocument();
    expect(within(rubric).getByText("Weight 50% · cites EXP-0 · must have")).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Why ranked here" })).toHaveTextContent("Rank 7 of 3");
    expect(screen.queryByRole("heading", { name: "Experience" })).not.toBeInTheDocument();
    await user.click(within(rubric).getByRole("button", { name: /API development/ }));
    expect(screen.getByRole("heading", { name: "Experience" })).toBeInTheDocument();
    expect(screen.getByText("Built several APIs.")).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Evidence checked" })).toBeInTheDocument();
  });

  it("Verification: the existing tab", async () => {
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("tab", { name: "Verification" }));
    expect(await screen.findByTestId("verification-summary")).toHaveTextContent(/Online/);
    expect(api.verification).toHaveBeenCalledWith("7");
  });

  it("CV: asks to show the identity first, then shows the PDF inline", async () => {
    vi.spyOn(api, "revealIdentity").mockResolvedValue({ name: "Jane Doe", email: "j@example.com", phone: null });
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("tab", { name: "CV" }));
    expect(screen.getByText(/The original CV shows the candidate's name/)).toBeInTheDocument();
    expect(screen.queryByTitle("Original CV")).not.toBeInTheDocument();
    await user.click(screen.getAllByRole("button", { name: "Show identity" }).at(-1));
    const frame = await screen.findByTitle("Original CV");
    expect(frame).toHaveAttribute("src", "/api/applications/7/cv");
    expect(screen.getByRole("link", { name: "Open in a new tab" })).toHaveAttribute("href", "/api/applications/7/cv");
  });

  it("Timeline: this application's history in order", async () => {
    api.timeline.mockResolvedValue([
      { id: 1, at: "2026-11-01T10:00:00", actor: "candidate", action: "application_created", text: "Application received from the candidate" },
      { id: 2, at: "2026-11-02T09:30:00", actor: "Sara Khan", action: "candidate_shortlisted", text: "Shortlisted by Sara Khan: Strong project work" },
    ]);
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("tab", { name: "Timeline" }));
    const items = within(await screen.findByRole("list", { name: "Timeline" })).getAllByRole("listitem");
    expect(items.map((li) => li.textContent)).toEqual([
      expect.stringContaining("Application received from the candidate"),
      expect.stringContaining("Shortlisted by Sara Khan: Strong project work"),
    ]);
  });

  it("opens on the tab named in the address", async () => {
    renderPage("recruiter", "/app/candidates/7?tab=notes");
    expect(await screen.findByRole("tab", { name: "Notes" })).toHaveAttribute("aria-selected", "true");
  });

  it("without scores it says so on Overview and Assessment", async () => {
    api.assessment.mockResolvedValue({ status: "none", flags: [], notes: [], dimensions: [], evidence: [] });
    const user = userEvent.setup();
    renderPage();
    expect(await screen.findByText("There are no scores to summarise yet.")).toBeInTheDocument();
    await user.click(screen.getByRole("tab", { name: "Assessment" }));
    expect(screen.getByText("There are no scores yet.")).toBeInTheDocument();
  });
});

describe("notes", () => {
  const note = (id, overrides = {}) => ({
    id,
    application_id: 7,
    author_id: 1,
    author_name: "Sara Khan",
    body: `Note ${id}`,
    visibility: "team",
    created_at: "2026-11-02T09:30:00",
    edited_at: null,
    can_edit: true,
    can_delete: true,
    ...overrides,
  });

  async function openNotes(user) {
    renderPage();
    await user.click(await screen.findByRole("tab", { name: "Notes" }));
  }

  it("lists notes and adds one", async () => {
    api.notes.mockResolvedValueOnce([note(1)]).mockResolvedValue([note(2, { body: "Asked about SQL" }), note(1)]);
    vi.spyOn(api, "addNote").mockResolvedValue(note(2));
    const user = userEvent.setup();
    await openNotes(user);
    expect(await screen.findByText("Note 1")).toBeInTheDocument();
    await user.type(screen.getByLabelText("Add a note"), "Asked about SQL");
    expect(screen.getByText("1985 characters left")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Add note" }));
    await waitFor(() => expect(api.addNote).toHaveBeenCalledWith("7", "Asked about SQL"));
    expect(await screen.findByText("Asked about SQL", { selector: "p" })).toBeInTheDocument();
  });

  it("will not add an empty note", async () => {
    api.notes.mockResolvedValue([]);
    const user = userEvent.setup();
    await openNotes(user);
    await screen.findByText("No notes yet.");
    expect(screen.getByRole("button", { name: "Add note" })).toBeDisabled();
    await user.type(screen.getByLabelText("Add a note"), "   ");
    expect(screen.getByRole("button", { name: "Add note" })).toBeDisabled();
  });

  it("edits an own note", async () => {
    api.notes.mockResolvedValue([note(1)]);
    vi.spyOn(api, "editNote").mockResolvedValue(note(1));
    const user = userEvent.setup();
    await openNotes(user);
    const card = (await screen.findByTestId("note-1"));
    await user.click(within(card).getByRole("button", { name: "Edit" }));
    const box = within(card).getByLabelText("Edit note");
    await user.clear(box);
    await user.type(box, "Better wording");
    await user.click(within(card).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(api.editNote).toHaveBeenCalledWith("7", 1, "Better wording"));
  });

  it("deletes after a confirmation", async () => {
    api.notes.mockResolvedValue([note(1)]);
    vi.spyOn(api, "deleteNote").mockResolvedValue(null);
    const user = userEvent.setup();
    await openNotes(user);
    const card = await screen.findByTestId("note-1");
    await user.click(within(card).getByRole("button", { name: "Delete" }));
    expect(api.deleteNote).not.toHaveBeenCalled();
    await user.click(within(card).getByRole("button", { name: "Confirm delete" }));
    await waitFor(() => expect(api.deleteNote).toHaveBeenCalledWith("7", 1));
  });

  it("offers edit and delete only where the server allows them", async () => {
    api.notes.mockResolvedValue([
      note(1, { author_name: "Omar Ali", can_edit: false, can_delete: false }),
      note(2, { author_name: "Omar Ali", can_edit: false, can_delete: true }),
    ]);
    const user = userEvent.setup();
    await openNotes(user);
    const first = await screen.findByTestId("note-1");
    expect(within(first).queryByRole("button")).not.toBeInTheDocument();
    const second = screen.getByTestId("note-2");
    expect(within(second).queryByRole("button", { name: "Edit" })).not.toBeInTheDocument();
    expect(within(second).getByRole("button", { name: "Delete" })).toBeInTheDocument();
  });

  it("shows the server's message when a note is refused", async () => {
    api.notes.mockResolvedValue([]);
    vi.spyOn(api, "addNote").mockRejectedValue(new ApiError("A note cannot be empty", 422));
    const user = userEvent.setup();
    await openNotes(user);
    await user.type(await screen.findByLabelText("Add a note"), "x");
    await user.click(screen.getByRole("button", { name: "Add note" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("A note cannot be empty");
  });
});

describe("stage actions", () => {
  it("offers the actions the stage allows and nothing else", async () => {
    renderPage();
    const group = await screen.findByRole("group", { name: "Candidate actions" });
    await screen.findByRole("button", { name: "Reject" });
    expect(within(group).getAllByRole("button").map((b) => b.textContent)).toEqual(["Re-assess", "Shortlist", "Reject"]);
  });

  it("offers undo for a shortlisted candidate", async () => {
    api.board.mockResolvedValue({ job: { id: 1 }, moves: MOVES, cards: [boardCard(7, { stage: "shortlisted", suggested: true })] });
    renderPage();
    const group = await screen.findByRole("group", { name: "Candidate actions" });
    await screen.findByRole("button", { name: "Undo shortlist" });
    expect(within(group).getAllByRole("button").map((b) => b.textContent)).toEqual(["Re-assess", "Undo shortlist"]);
  });

  it("shortlists a suggested candidate with one click, without a reason", async () => {
    vi.spyOn(api, "decide").mockResolvedValue({});
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: "Shortlist" }));
    await waitFor(() => expect(api.decide).toHaveBeenCalledWith("7", "shortlist", undefined));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(await screen.findByText("CV-000007: shortlist recorded.")).toBeInTheDocument();
  });

  it("asks for a reason when shortlisting someone the system did not suggest", async () => {
    api.board.mockResolvedValue({ job: { id: 1 }, moves: MOVES, cards: [boardCard(7, { suggested: false })] });
    vi.spyOn(api, "decide").mockResolvedValue({});
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: "Shortlist" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("This goes against the suggestion")).toBeInTheDocument();
    expect(api.decide).not.toHaveBeenCalled();
    await user.type(within(dialog).getByLabelText("Reason"), "Strong portfolio of projects");
    await user.click(within(dialog).getByRole("button", { name: "Shortlist" }));
    await waitFor(() => expect(api.decide).toHaveBeenCalledWith("7", "shortlist", "Strong portfolio of projects"));
  });

  it("always asks for a reason to reject, even a candidate the system did not suggest", async () => {
    api.board.mockResolvedValue({ job: { id: 1 }, moves: MOVES, cards: [boardCard(7, { suggested: false })] });
    vi.spyOn(api, "decide").mockResolvedValue({});
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: "Reject" }));
    const dialog = await screen.findByRole("dialog", { name: "Reject CV-000007" });
    const confirm = within(dialog).getByRole("button", { name: "Reject" });
    expect(confirm).toBeDisabled();
    await user.type(within(dialog).getByLabelText("Reason"), "Not what we need right now");
    expect(confirm).toBeEnabled();
    await user.click(confirm);
    await waitFor(() => expect(api.decide).toHaveBeenCalledWith("7", "reject", "Not what we need right now"));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });

  it("cancelling the reason dialog sends nothing", async () => {
    vi.spyOn(api, "decide").mockResolvedValue({});
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: "Reject" }));
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(api.decide).not.toHaveBeenCalled();
  });

  it("shows the server's refusal inside the dialog and keeps it open", async () => {
    vi.spyOn(api, "decide").mockRejectedValue(new ApiError("Application 7 is 'rejected'", 409));
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: "Reject" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Reason"), "Not what we need right now");
    await user.click(within(dialog).getByRole("button", { name: "Reject" }));
    expect(await within(dialog).findByText("Application 7 is 'rejected'")).toBeInTheDocument();
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });

  it("tells a person when the server refuses a one-click decision", async () => {
    vi.spyOn(api, "decide").mockRejectedValue(new ApiError("Application 7 is 'rejected'", 409));
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: "Shortlist" }));
    expect(await screen.findByText("Application 7 is 'rejected'")).toBeInTheDocument();
  });
});

describe("keyboard shortcuts", () => {
  const press = (key, target = document.body) => fireEvent.keyDown(target, { key });

  it("j goes to the next candidate in the ranking order", async () => {
    renderPage();
    await screen.findByRole("heading", { name: "CV-000007" });
    await screen.findByRole("button", { name: "Reject" }); // the board has loaded
    press("j");
    expect(screen.getByTestId("where")).toHaveTextContent("/app/candidates/8");
  });

  it("k goes back, and the ends of the list stay put", async () => {
    renderPage("recruiter", "/app/candidates/6");
    api.application.mockResolvedValue({ id: 6, job_id: 1, parse_status: "parsed", stage: "screened" });
    await screen.findByRole("heading", { name: "CV-000006" });
    await screen.findByRole("button", { name: "Reject" });
    press("k");
    expect(screen.getByTestId("where")).toHaveTextContent("/app/candidates/6");
    press("j");
    expect(screen.getByTestId("where")).toHaveTextContent("/app/candidates/7");
    press("k");
    expect(screen.getByTestId("where")).toHaveTextContent("/app/candidates/6");
  });

  it("the next and previous buttons do what j and k do", async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByRole("button", { name: "Reject" });
    expect(screen.getByRole("link", { name: "Next candidate" })).toHaveAttribute("href", "/app/candidates/8");
    expect(screen.getByRole("link", { name: "Previous candidate" })).toHaveAttribute("href", "/app/candidates/6");
    await user.click(screen.getByRole("link", { name: "Next candidate" }));
    expect(screen.getByTestId("where")).toHaveTextContent("/app/candidates/8");
  });

  it("r opens the reason dialog and s shortlists a suggested candidate", async () => {
    vi.spyOn(api, "decide").mockResolvedValue({});
    renderPage();
    await screen.findByRole("button", { name: "Reject" });
    press("r");
    expect(within(await screen.findByRole("dialog")).getByRole("heading")).toHaveTextContent("Reject CV-000007");
    await userEvent.setup().click(within(screen.getByRole("dialog")).getByRole("button", { name: "Cancel" }));
    press("s");
    await waitFor(() => expect(api.decide).toHaveBeenCalledWith("7", "shortlist", undefined));
  });

  it("says so when the key does not apply to the stage", async () => {
    api.board.mockResolvedValue({ job: { id: 1 }, moves: MOVES, cards: [boardCard(7, { stage: "shortlisted" })] });
    renderPage();
    await screen.findByRole("button", { name: "Undo shortlist" });
    press("s");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.getByText(/Shortlist is not possible while the candidate is shortlisted/)).toBeInTheDocument();
  });

  it("do nothing while typing in a field or while a dialog is open", async () => {
    api.notes.mockResolvedValue([]);
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("tab", { name: "Notes" }));
    const box = await screen.findByLabelText("Add a note");
    await user.type(box, "jskr");
    expect(box).toHaveValue("jskr");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.getByTestId("where")).toHaveTextContent("/app/candidates/7");

    await screen.findByRole("button", { name: "Reject" });
    press("r");
    await screen.findByRole("dialog");
    press("j");
    expect(screen.getByTestId("where")).toHaveTextContent("/app/candidates/7");
  });

  it("? shows and hides the shortcut list", async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByRole("heading", { name: "CV-000007" });
    expect(screen.queryByRole("note", { name: "Keyboard shortcuts" })).not.toBeInTheDocument();
    press("?");
    const help = await screen.findByRole("note", { name: "Keyboard shortcuts" });
    for (const key of ["j", "k", "s", "r"]) expect(within(help).getByText(key)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Keyboard shortcuts" }));
    expect(screen.queryByRole("note", { name: "Keyboard shortcuts" })).not.toBeInTheDocument();
  });
});

describe("interviewer", () => {
  it("sees the assessment, verification and notes, and none of the recruiter's tools", async () => {
    renderPage("interviewer");
    expect(await screen.findByRole("heading", { name: "CV-000007" })).toBeInTheDocument();
    expect(screen.getAllByRole("tab").map((t) => t.textContent)).toEqual(["Assessment", "Verification", "Interviews", "Notes"]);
    expect(screen.queryByRole("button", { name: "Show identity" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Re-assess" })).not.toBeInTheDocument();
    expect(screen.queryByRole("group", { name: "Candidate actions" })).not.toBeInTheDocument();
    expect(api.board).not.toHaveBeenCalled();
    expect(api.ranking).not.toHaveBeenCalled();
    act(() => {
      fireEvent.keyDown(document.body, { key: "s" });
    });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });
});

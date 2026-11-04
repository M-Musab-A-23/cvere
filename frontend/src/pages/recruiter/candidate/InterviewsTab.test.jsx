import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../../../api.js";
import InterviewsTab from "./InterviewsTab.jsx";

const STAGE = {
  id: 2,
  name: "Technical",
  position: 1,
  duration_minutes: 60,
  dimension_keys: ["python", "sql"],
  interviewers: [{ id: 7, full_name: "Ira Khan" }],
};
const KIT = {
  id: 5,
  version: 1,
  status: "ready",
  source: "llm",
  seconds: 41.2,
  notes: ["Dropped a Python question: protected attribute 'age'."],
  dimensions: [
    {
      key: "python",
      name: "Python",
      anchors: { 1: "None", 5: "Several services" },
      questions: [
        {
          id: "python-q1",
          text: "Tell me about the payments API.",
          purpose: "verify a claim",
          claim_id: "proj-0",
          claim_text: "Built a payments API",
          strong_answer: "A deployed service with tests.",
          source: "llm",
        },
      ],
    },
  ],
};
const RESULTS = {
  application_id: 9,
  stage: "interviewed",
  bookings: [{ id: 30, stage_id: 2, starts_at: "2026-11-12T10:00:00Z", ends_at: "2026-11-12T11:00:00Z" }],
  dimensions: [
    {
      key: "python",
      name: "Python",
      cv_level: 4,
      interview: [
        { scorecard_id: 1, interviewer: "Ira Khan", stage: "Technical", level: 5, notes: "" },
        { scorecard_id: 2, interviewer: "Omar Ali", stage: "Technical", level: 3, notes: "" },
      ],
      not_assessed: [],
      mean: 4,
      spread: 2,
      disagree: true,
    },
    {
      key: "sql",
      name: "SQL",
      cv_level: null,
      interview: [{ scorecard_id: 1, interviewer: "Ira Khan", stage: "Technical", level: 3, notes: "" }],
      not_assessed: [{ scorecard_id: 2, interviewer: "Omar Ali", stage: "Technical", level: null, notes: "" }],
      mean: 3,
      spread: 0,
      disagree: false,
    },
  ],
  recommendations: [
    { scorecard_id: 1, interviewer: "Ira Khan", stage: "Technical", recommendation: "strong_yes", summary: "Clear.", lint_warnings: [], kit_version: 1 },
    { scorecard_id: 2, interviewer: "Omar Ali", stage: "Technical", recommendation: "no", summary: "", lint_warnings: [{ term: "age" }], kit_version: 1 },
  ],
  pending: [],
  note: "Interview levels are shown beside the CV-based assessment and are not merged into it; the ranking is unchanged.",
};

function renderTab(staff = true) {
  return render(
    <MemoryRouter>
      <InterviewsTab applicationId={9} staff={staff} />
    </MemoryRouter>
  );
}

afterEach(() => vi.restoreAllMocks());

describe("candidate page, Interviews tab", () => {
  beforeEach(() => {
    vi.spyOn(api, "interviewResults").mockResolvedValue({ ...RESULTS, bookings: [], dimensions: [], recommendations: [] });
  });

  it("invites to a stage and shows the message to copy, once", async () => {
    vi.spyOn(api, "applicationInterviews").mockResolvedValue({
      application_id: 9,
      stage: "shortlisted",
      stages: [{ stage: STAGE, invitation: null, kit: null }],
    });
    vi.spyOn(api, "invite").mockResolvedValue({
      invitation: { id: 3 },
      link: "http://localhost:5173/status/abc",
      message: "Hello, please book: http://localhost:5173/status/abc",
      kit: { ...KIT, status: "generating" },
    });
    const user = userEvent.setup();
    renderTab();
    await user.click(await screen.findByRole("button", { name: "Invite to this stage" }));
    expect(api.invite).toHaveBeenCalledWith(9, 2);
    expect(await screen.findByLabelText("Invitation message")).toHaveValue(
      "Hello, please book: http://localhost:5173/status/abc"
    );
    expect(screen.getByText(/Nothing is emailed/)).toBeInTheDocument();
  });

  it("shows the kit questions with their purpose, the claim they target and a strong answer", async () => {
    vi.spyOn(api, "applicationInterviews").mockResolvedValue({
      application_id: 9,
      stage: "shortlisted",
      stages: [{ stage: STAGE, invitation: { id: 3, invited_by: "Sam" }, kit: KIT }],
    });
    renderTab();
    const python = await screen.findByRole("region", { name: "Questions on Python" });
    expect(within(python).getByText("Tell me about the payments API.")).toBeInTheDocument();
    expect(within(python).getByText("verify a claim")).toBeInTheDocument();
    expect(within(python).getByText(/Built a payments API/)).toBeInTheDocument();
    expect(within(python).getByText("A deployed service with tests.")).toBeInTheDocument();
    expect(screen.getByText(/Version 1 · written by the local model · 41.2 s/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Regenerate" })).toBeInTheDocument();
  });

  it("puts interview levels beside the CV-based level and flags a disagreement", async () => {
    api.interviewResults.mockResolvedValue(RESULTS);
    vi.spyOn(api, "applicationInterviews").mockResolvedValue({
      application_id: 9,
      stage: "interviewed",
      stages: [{ stage: STAGE, invitation: { id: 3, invited_by: "Sam" }, kit: KIT }],
    });
    renderTab();
    const table = await screen.findByRole("table");
    const headers = within(table).getAllByRole("columnheader").map((h) => h.textContent);
    expect(headers).toEqual(["Dimension", "CV-based level", "Ira Khan (Technical)", "Omar Ali (Technical)", "Interview mean", "Spread"]);
    const python = within(table).getByRole("row", { name: /Python/ });
    expect(within(python).getAllByRole("cell").map((c) => c.textContent)).toEqual(["4", "5", "3", "4", "2 Interviewers disagree"]);
    const sql = within(table).getByRole("row", { name: /SQL/ });
    expect(within(sql).getAllByRole("cell").map((c) => c.textContent)).toEqual(["No evidence", "3", "Not assessed", "3", "0"]);
    expect(screen.getByText("Strong yes")).toBeInTheDocument();
    expect(screen.getByText("Submitted despite a bias-check warning")).toBeInTheDocument();
    expect(screen.getByText(/not merged into it/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open the interview page" })).toHaveAttribute("href", "/recruiter/interviews/30");
  });

  it("asks for a reason before a recruiter cancels a booking", async () => {
    api.interviewResults.mockResolvedValue(RESULTS);
    vi.spyOn(api, "applicationInterviews").mockResolvedValue({
      application_id: 9,
      stage: "interview_scheduled",
      stages: [{ stage: STAGE, invitation: { id: 3, invited_by: "Sam" }, kit: KIT }],
    });
    vi.spyOn(api, "cancelBooking").mockResolvedValue({});
    const user = userEvent.setup();
    renderTab();
    await user.click(await screen.findByRole("button", { name: "Cancel interview" }));
    const confirm = screen.getByRole("button", { name: "Cancel the interview" });
    expect(confirm).toBeDisabled();
    await user.type(screen.getByLabelText(/Reason/), "Role put on hold");
    await user.click(confirm);
    expect(api.cancelBooking).toHaveBeenCalledWith(30, "Role put on hold");
  });

  it("gives an interviewer the kit but no invitation, booking or results controls", async () => {
    vi.spyOn(api, "applicationInterviews").mockResolvedValue({
      application_id: 9,
      stage: "shortlisted",
      stages: [{ stage: STAGE, invitation: { id: 3, invited_by: "Sam" }, kit: KIT }],
    });
    renderTab(false);
    expect(await screen.findByText("Tell me about the payments API.")).toBeInTheDocument();
    expect(api.interviewResults).not.toHaveBeenCalled();
    expect(screen.queryByRole("button", { name: "Regenerate" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Copy invitation message" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Edit questions" })).toBeInTheDocument();
  });
});

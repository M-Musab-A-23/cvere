import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../../../../../api.js";
import { ToastProvider } from "../../../../../components/ui/Toast";
import { InterviewsTab } from "./InterviewsTab";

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
const person = (id: number, name: string, level: number | null) => ({
  scorecard_id: id,
  interviewer: name,
  stage: "Technical",
  level,
  notes: "",
});
const RESULTS = {
  application_id: 9,
  stage: "interviewed",
  bookings: [{ id: 30, stage_id: 2, starts_at: "2026-11-12T10:00:00Z", ends_at: "2026-11-12T11:00:00Z" }],
  dimensions: [
    {
      key: "python",
      name: "Python",
      cv_level: 4,
      interview: [person(1, "Ira Khan", 5), person(2, "Omar Ali", 3)],
      not_assessed: [],
      mean: 4,
      spread: 2,
      disagree: true,
    },
    {
      key: "sql",
      name: "SQL",
      cv_level: null,
      interview: [person(1, "Ira Khan", 3)],
      not_assessed: [person(2, "Omar Ali", null)],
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

const interviews = (stage: string, entries: unknown[]) => ({ application_id: 9, stage, stages: entries });
const invited = { stage: STAGE, invitation: { id: 3, invited_by: "Sam" }, kit: KIT };

function renderTab(staff = true, jobId: number | undefined = 4) {
  return render(
    <MemoryRouter>
      <ToastProvider>
        <InterviewsTab applicationId="9" staff={staff} jobId={jobId} />
      </ToastProvider>
    </MemoryRouter>
  );
}

const mockResults = (value: unknown) => vi.spyOn(api, "interviewResults").mockResolvedValue(value as never);
const mockInterviews = (value: unknown) => vi.spyOn(api, "applicationInterviews").mockResolvedValue(value as never);

afterEach(() => vi.restoreAllMocks());

describe("candidate page, Interviews tab", () => {
  beforeEach(() => {
    mockResults({ ...RESULTS, bookings: [], dimensions: [], recommendations: [] });
  });

  it("invites to a stage and shows the message to copy, once", async () => {
    mockInterviews(interviews("shortlisted", [{ stage: STAGE, invitation: null, kit: null }]));
    vi.spyOn(api, "invite").mockResolvedValue({
      invitation: { id: 3 },
      link: "http://localhost:5173/status/abc",
      message: "Hello, please book: http://localhost:5173/status/abc",
      kit: { ...KIT, status: "generating" },
    } as never);
    const user = userEvent.setup();
    renderTab();
    await user.click(await screen.findByRole("button", { name: "Invite to this stage" }));
    expect(api.invite).toHaveBeenCalledWith("9", 2);
    expect(await screen.findByLabelText("Invitation message")).toHaveValue("Hello, please book: http://localhost:5173/status/abc");
    expect(screen.getByText(/Nothing is emailed/)).toBeInTheDocument();
  });

  it("does not offer an invitation to a candidate who is not shortlisted", async () => {
    mockInterviews(interviews("screened", [{ stage: STAGE, invitation: null, kit: null }]));
    renderTab();
    expect(await screen.findByRole("button", { name: "Invite to this stage" })).toBeDisabled();
  });

  it("lists the stages in a table with the interviewer, the time and the status", async () => {
    mockResults(RESULTS);
    mockInterviews(
      interviews("interview_scheduled", [invited, { stage: { ...STAGE, id: 3, name: "Culture", position: 2 }, invitation: null, kit: null }])
    );
    renderTab();
    const table = await screen.findByRole("table", { name: "Interview stages for this candidate" });
    const rows = within(table).getAllByRole("row");
    expect(within(rows[1]).getByText("Booked")).toBeInTheDocument();
    expect(within(rows[1]).getByText("Ira Khan")).toBeInTheDocument();
    expect(within(rows[2]).getByText("Not invited")).toBeInTheDocument();
    expect(within(rows[2]).getByText("Not scheduled")).toBeInTheDocument();
  });

  it("shows the kit questions with their purpose, the claim they target and a strong answer", async () => {
    mockInterviews(interviews("shortlisted", [invited]));
    renderTab();
    const python = await screen.findByRole("region", { name: "Questions on Python" });
    expect(within(python).getByText("Tell me about the payments API.")).toBeInTheDocument();
    expect(within(python).getByText("verify a claim")).toBeInTheDocument();
    expect(within(python).getByText(/Built a payments API/)).toBeInTheDocument();
    expect(within(python).getByText("A deployed service with tests.")).toBeInTheDocument();
    expect(screen.getByText(/Version 1 · written by the local model · 41.2 s/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Regenerate" })).toBeInTheDocument();
  });

  it("puts interview levels beside the CV-based level", async () => {
    mockResults(RESULTS);
    mockInterviews(interviews("interviewed", [invited]));
    renderTab();
    const table = await screen.findByRole("table", { name: "Interview levels by dimension" });
    const headers = within(table).getAllByRole("columnheader").map((h) => h.textContent);
    expect(headers).toEqual(["Dimension", "CV-based level", "Ira Khan (Technical)", "Omar Ali (Technical)", "Interview mean", "Spread"]);
    const python = within(table).getByRole("row", { name: /Python/ });
    expect(within(python).getAllByRole("cell").map((c) => c.textContent?.trim())).toEqual(["Python", "4", "5", "3", "4", "2 Disagree"]);
    const sql = within(table).getByRole("row", { name: /SQL/ });
    expect(within(sql).getAllByRole("cell").map((c) => c.textContent?.trim())).toEqual(["SQL", "No evidence", "3", "Not assessed", "3", "0"]);
    expect(screen.getByText("Strong yes")).toBeInTheDocument();
    expect(screen.getByText("Submitted despite a bias-check warning")).toBeInTheDocument();
    expect(screen.getByText(/not merged into it/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open the interview page" })).toHaveAttribute("href", "/app/interviews/30");
  });

  it("shows the disagreement as a warning that names the dimension", async () => {
    mockResults(RESULTS);
    mockInterviews(interviews("interviewed", [invited]));
    renderTab();
    const note = await screen.findByRole("note");
    expect(note).toHaveTextContent("Interviewers disagree");
    expect(note).toHaveTextContent("far apart on Python");
  });

  it("shows no disagreement warning when the interviewers agree", async () => {
    mockResults({ ...RESULTS, dimensions: RESULTS.dimensions.map((d) => ({ ...d, disagree: false })) });
    mockInterviews(interviews("interviewed", [invited]));
    renderTab();
    await screen.findByRole("table", { name: "Interview levels by dimension" });
    expect(screen.queryByText("Interviewers disagree")).not.toBeInTheDocument();
  });

  it("asks for a reason before a recruiter cancels a booking", async () => {
    mockResults(RESULTS);
    mockInterviews(interviews("interview_scheduled", [invited]));
    vi.spyOn(api, "cancelBooking").mockResolvedValue({} as never);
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
    mockInterviews(interviews("shortlisted", [invited]));
    renderTab(false);
    expect(await screen.findByText("Tell me about the payments API.")).toBeInTheDocument();
    expect(api.interviewResults).not.toHaveBeenCalled();
    expect(screen.queryByRole("button", { name: "Regenerate" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Copy invitation message" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Invite to this stage" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Edit questions" })).toBeInTheDocument();
  });

  it("offers staff to add a stage when the job has none", async () => {
    mockInterviews(interviews("shortlisted", []));
    renderTab();
    expect(await screen.findByText("No interview stage yet")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Add a stage" })).toHaveAttribute("href", "/app/jobs/4?tab=interviews");
  });

  it("does not offer an interviewer to add a stage", async () => {
    mockInterviews(interviews("shortlisted", []));
    renderTab(false);
    expect(await screen.findByText("No interview stage for you")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Add a stage" })).not.toBeInTheDocument();
  });

  it("shows an error and loads again at once on retry", async () => {
    const spy = vi.spyOn(api, "applicationInterviews").mockRejectedValueOnce(new Error("Boom"));
    renderTab();
    expect(await screen.findByText("Boom")).toBeInTheDocument();
    spy.mockResolvedValue(interviews("shortlisted", []) as never);
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("No interview stage yet")).toBeInTheDocument();
  });
});

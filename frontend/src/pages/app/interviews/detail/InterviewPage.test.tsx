import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../../../../api.js";
import { renderPage, signInAs } from "../../testing";
import InterviewPage from "./InterviewPage";

const anchors = (name: string) => [1, 2, 3, 4, 5].map((level) => ({ level, description: `${name} at level ${level}.` }));
const DIMENSIONS = [
  { key: "python", name: "Python", description: "Builds services.", anchors: anchors("Python") },
  { key: "sql", name: "SQL", description: "Designs schemas.", anchors: anchors("SQL") },
];
const BOOKING = { id: 30, stage_id: 2, starts_at: "2026-11-12T10:00:00Z", ends_at: "2026-11-12T11:00:00Z", label: "CV-000009" };

function page(extra = {}) {
  return {
    booking: BOOKING,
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

const show = () => renderPage(<InterviewPage />, { path: "/app/interviews/30", pattern: "/app/interviews/:bookingId" });

afterEach(() => vi.restoreAllMocks());

describe("InterviewPage", () => {
  it("shows a skeleton while loading", () => {
    signInAs("interviewer");
    vi.spyOn(api, "interview").mockReturnValue(new Promise(() => undefined));
    show();
    expect(screen.getByRole("status", { name: "Loading the interview" })).toBeInTheDocument();
  });

  it("shows an error and loads again at once on retry", async () => {
    signInAs("interviewer");
    const spy = vi.spyOn(api, "interview").mockRejectedValueOnce(new Error("Not your interview"));
    const user = userEvent.setup();
    show();
    expect(await screen.findByText("Not your interview")).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1, name: "Interview not available" })).toBeInTheDocument();
    spy.mockReturnValue(new Promise(() => undefined));
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(screen.getByRole("status", { name: "Loading the interview" })).toBeInTheDocument();
  });

  it("shows the code, the kit and the form, and hides the others' scorecards without asking for them", async () => {
    signInAs("interviewer");
    vi.spyOn(api, "interview").mockResolvedValue(page() as never);
    const others = vi.spyOn(api, "bookingScorecards");
    show();
    expect(await screen.findByRole("heading", { level: 1, name: "CV-000009 · Technical" })).toBeInTheDocument();
    expect(screen.getByText("How did you test the billing service?")).toBeInTheDocument();
    expect(screen.getByRole("form", { name: "Scorecard" })).toBeInTheDocument();
    expect(screen.getByText(/stay hidden until you submit your own/)).toBeInTheDocument();
    expect(others).not.toHaveBeenCalled();
    expect(screen.getByRole("link", { name: /Calendar file/ })).toHaveAttribute("href", "/api/interview-bookings/30/ics");
  });

  it("does not let the scorecard be submitted until it is complete", async () => {
    signInAs("interviewer");
    vi.spyOn(api, "interview").mockResolvedValue(page() as never);
    vi.spyOn(api, "saveScorecard").mockResolvedValue({} as never);
    const user = userEvent.setup();
    show();
    const submit = await screen.findByRole("button", { name: "Submit scorecard" });
    expect(submit).toBeDisabled();
    expect(screen.getByText(/Still needed: Python, SQL, the overall recommendation/)).toBeInTheDocument();
    await user.click(screen.getByRole("radio", { name: "Python level 4" }));
    await user.click(screen.getByRole("radio", { name: "SQL not assessed" }));
    await user.click(screen.getByRole("radio", { name: "Yes" }));
    expect(submit).toBeEnabled();
  });

  it("shows the others' scorecards once the interviewer's own is submitted", async () => {
    signInAs("interviewer");
    vi.spyOn(api, "interview").mockResolvedValue(
      page({
        scorecard: { status: "submitted", ratings: { python: { level: 5 }, sql: { level: 3 } }, recommendation: "yes", summary: "" },
        others_visible: true,
      }) as never
    );
    vi.spyOn(api, "bookingScorecards").mockResolvedValue([
      { id: 1, interviewer: "Omar Ali", recommendation: "no", ratings: { python: { level: 3, notes: "Unsure on tests" } }, summary: "" },
    ] as never);
    show();
    const others = await screen.findByRole("region", { name: "Submitted scorecards" });
    expect(within(others).getByText(/Omar Ali/)).toBeInTheDocument();
    expect(within(others).getByText("Python: 3 · Unsure on tests")).toBeInTheDocument();
    expect(screen.getByText("Submitted and locked")).toBeInTheDocument();
  });

  it("reloads after a submission and confirms it", async () => {
    signInAs("interviewer");
    const load = vi.spyOn(api, "interview").mockResolvedValue(page() as never);
    vi.spyOn(api, "saveScorecard").mockResolvedValue({} as never);
    vi.spyOn(api, "submitScorecard").mockResolvedValue({ submitted: true, warnings: [] } as never);
    const user = userEvent.setup();
    show();
    await user.click(await screen.findByRole("radio", { name: "Python level 4" }));
    await user.click(screen.getByRole("radio", { name: "SQL level 2" }));
    await user.click(screen.getByRole("radio", { name: "Yes" }));
    await user.click(screen.getByRole("button", { name: "Submit scorecard" }));
    expect(await screen.findByText("Scorecard submitted")).toBeInTheDocument();
    await waitFor(() => expect(load).toHaveBeenCalledTimes(2));
  });

  it("warns that the kit may be out of date when the candidate was assessed again", async () => {
    signInAs("interviewer");
    const fresh = page();
    vi.spyOn(api, "interview").mockResolvedValue(page({ kit: { ...fresh.kit, stale: true } }) as never);
    show();
    expect(await screen.findByText(/Kit may be out of date, regenerate/)).toBeInTheDocument();
  });

  it("gives someone off the panel no scorecard and no kit editing", async () => {
    signInAs("recruiter");
    vi.spyOn(api, "interview").mockResolvedValue(page({ on_panel: false }) as never);
    show();
    expect(await screen.findByText("No scorecard for you")).toBeInTheDocument();
    expect(screen.queryByRole("form", { name: "Scorecard" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Edit questions" })).not.toBeInTheDocument();
  });
});

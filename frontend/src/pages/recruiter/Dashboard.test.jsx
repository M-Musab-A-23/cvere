import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../../api.js";
import * as auth from "../../auth/AuthContext.jsx";
import Dashboard, { closingText } from "./Dashboard.jsx";

function dashboard(overrides = {}) {
  return {
    jobs: [
      {
        id: 7,
        title: "Lecturer in Computing",
        department: "CS",
        closes_at: "2026-11-20",
        days_until_closing: 9,
        counts: { applied: 2, screened: 5, shortlisted: 1, rejected: 3, later: 0 },
        total: 11,
        suggested_undecided: 2,
      },
      {
        id: 8,
        title: "Lab Assistant",
        closes_at: null,
        days_until_closing: null,
        counts: { applied: 0, screened: 0, shortlisted: 0, rejected: 0, later: 0 },
        total: 0,
        suggested_undecided: 0,
      },
    ],
    attention: {
      rubrics: [{ rubric_id: 4, version: 2, job_id: 8, job_title: "Lab Assistant" }],
      flagged: [
        {
          application_id: 12,
          label: "CV-000012",
          job_id: 7,
          job_title: "Lecturer in Computing",
          flags: ["must_have_gap", "ownership_check"],
        },
      ],
      failed_jobs: [
        { id: 31, kind: "assess", target_id: 14, application_id: 14, job_id: 7, error: "Model timed out", attempts: 2 },
      ],
      parse_failed: [{ application_id: 15, label: "CV-000015", job_id: 7, job_title: "Lecturer in Computing" }],
    },
    queue: {
      counts: {},
      by_kind: {
        parse: { queued: 1, running: 0, done: 9, failed: 0, cancelled: 0 },
        assess: { queued: 2, running: 1, done: 4, failed: 1, cancelled: 0 },
      },
      running: [{ id: 5, kind: "assess", elapsed_seconds: 42.4 }],
      model: { busy: true, queued: 3, running: null },
    },
    ...overrides,
  };
}

function renderDashboard(role = "admin") {
  vi.spyOn(auth, "useAuth").mockReturnValue({ user: { id: 1, role, full_name: "Sam" } });
  return render(
    <MemoryRouter>
      <Dashboard />
    </MemoryRouter>
  );
}

beforeEach(() => vi.spyOn(api, "dashboard").mockResolvedValue(dashboard()));
afterEach(() => vi.restoreAllMocks());

describe("Dashboard", () => {
  it("shows a card per open job with stage counts, suggestions and days until closing", async () => {
    renderDashboard();
    const card = await screen.findByRole("article", { name: "Lecturer in Computing" });
    expect(within(card).getByText(/Closes in 9 days/)).toBeInTheDocument();
    expect(within(card).getByTestId("count-7-screened")).toHaveTextContent("5");
    expect(within(card).getByTestId("count-7-rejected")).toHaveTextContent("3");
    expect(within(card).getByText(/2 candidates to decide/)).toBeInTheDocument();
    expect(within(card).getByRole("link", { name: "Lecturer in Computing" })).toHaveAttribute(
      "href",
      "/recruiter/jobs/7/board"
    );
    const other = screen.getByRole("article", { name: "Lab Assistant" });
    expect(within(other).getByText("No closing date")).toBeInTheDocument();
    expect(within(other).getByText(/No suggested candidates/)).toBeInTheDocument();
  });

  it("lists what needs attention with links", async () => {
    renderDashboard();
    const section = (await screen.findByRole("heading", { name: "Needs attention" })).closest("section");
    expect(within(section).getByText(/rubric version 2 is a draft/)).toBeInTheDocument();
    expect(within(section).getByRole("link", { name: "CV-000012" })).toHaveAttribute(
      "href",
      "/recruiter/applications/12"
    );
    expect(within(section).getByText("Must-have gap")).toBeInTheDocument();
    expect(within(section).getByText("Ownership check")).toBeInTheDocument();
    expect(within(section).getByRole("link", { name: "CV-000015" })).toBeInTheDocument();
    expect(within(section).getByText(/Model timed out/)).toBeInTheDocument();
  });

  it("lists offers to approve, decisions against the panel, old holds and review requests", async () => {
    const base = { application_id: 21, label: "CV-000021", job_id: 7, job_title: "Lecturer in Computing" };
    api.dashboard.mockResolvedValue(
      dashboard({
        attention: {
          rubrics: [],
          flagged: [],
          failed_jobs: [],
          parse_failed: [],
          offers_awaiting_approval: [{ ...base, decision_id: 1, proposed_by: "Rae Recruiter", own: false }],
          against_panel: [{ ...base, application_id: 22, label: "CV-000022", decision_id: 2, outcome: "offer", proposed_by: "Rae Recruiter" }],
          old_holds: [{ ...base, application_id: 23, label: "CV-000023", decision_id: 3, proposed_at: "2026-11-01T09:00:00" }],
          review_requests: [{ ...base, application_id: 24, label: "CV-000024", review_id: 4 }],
        },
      })
    );
    renderDashboard("admin");
    const section = (await screen.findByRole("heading", { name: "Needs attention" })).closest("section");
    expect(within(section).getByText("Offers waiting for your approval")).toBeInTheDocument();
    expect(within(section).getByRole("link", { name: "CV-000021" })).toHaveAttribute("href", "/recruiter/approvals");
    expect(within(section).getByText("Decisions against the panel")).toBeInTheDocument();
    expect(within(section).getByText("Against panel")).toBeInTheDocument();
    expect(within(section).getByRole("link", { name: "CV-000022" })).toHaveAttribute(
      "href",
      "/recruiter/applications/22?tab=decision"
    );
    expect(within(section).getByText("On hold for more than a week")).toBeInTheDocument();
    expect(within(section).getByRole("link", { name: "CV-000024" })).toHaveAttribute("href", "/recruiter/reviews");
    expect(within(section).queryByText("Nothing needs attention.")).not.toBeInTheDocument();
  });

  it("shows admins the jobs with fairness flags, linked to the report", async () => {
    api.dashboard.mockResolvedValue(
      dashboard({
        attention: {
          rubrics: [],
          flagged: [],
          failed_jobs: [],
          parse_failed: [],
          fairness_flags: [{ job_id: 9, job_title: "Demo job", flag_count: 2, attributes: ["Gender"] }],
        },
      })
    );
    renderDashboard("admin");
    const section = (await screen.findByRole("heading", { name: "Needs attention" })).closest("section");
    expect(within(section).getByText("Fairness flags")).toBeInTheDocument();
    expect(within(section).getByRole("link", { name: "Demo job" })).toHaveAttribute("href", "/recruiter/fairness?job=9");
    expect(within(section).getByText(/2 flags in the fairness report \(Gender\)/)).toBeInTheDocument();
  });

  it("lets an admin retry a failed job", async () => {
    vi.spyOn(api, "retryJob").mockResolvedValue({ id: 31, status: "queued" });
    const user = userEvent.setup();
    renderDashboard("admin");
    await user.click(await screen.findByRole("button", { name: "Retry" }));
    await waitFor(() => expect(api.retryJob).toHaveBeenCalledWith(31));
  });

  it("offers no retry to a recruiter", async () => {
    renderDashboard("recruiter");
    await screen.findByText(/Model timed out/);
    expect(screen.queryByRole("button", { name: "Retry" })).not.toBeInTheDocument();
    expect(screen.getByText(/an admin can retry it/)).toBeInTheDocument();
  });

  it("shows the running job and counts by kind in the queue panel", async () => {
    renderDashboard();
    const panel = (await screen.findByRole("heading", { name: "Queue" })).closest("section");
    expect(within(panel).getByText(/Running: Assessing a CV \(42 s\)/)).toBeInTheDocument();
    const row = within(panel).getByRole("row", { name: /Assessing a CV/ });
    expect(within(row).getAllByRole("cell").map((c) => c.textContent)).toEqual(["2", "1", "4", "1"]);
  });

  it("says so when nothing needs attention", async () => {
    api.dashboard.mockResolvedValue(
      dashboard({ attention: { rubrics: [], flagged: [], failed_jobs: [], parse_failed: [] } })
    );
    renderDashboard();
    expect(await screen.findByText("Nothing needs attention.")).toBeInTheDocument();
  });

  it("describes closing dates", () => {
    expect(closingText(null)).toBe("No closing date");
    expect(closingText(0)).toBe("Closes today");
    expect(closingText(1)).toBe("Closes in 1 day");
    expect(closingText(-2)).toBe("Closed 2 days ago");
  });
});

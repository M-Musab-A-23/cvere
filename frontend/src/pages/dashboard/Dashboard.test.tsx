import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../../api.js";
import * as auth from "../../auth/AuthContext.jsx";
import { DashboardProvider } from "../../components/app/DashboardData";
import type { Dashboard as DashboardData } from "../../types/api";
import Dashboard from "./Dashboard";
import { closingText } from "./helpers";

function dashboard(overrides: Partial<DashboardData> = {}): DashboardData {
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
        department: null,
        closes_at: null,
        days_until_closing: null,
        counts: { applied: 0, screened: 0, shortlisted: 0, rejected: 0, later: 4 },
        total: 4,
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
      model: { busy: true, queued: 3, running: { id: 5, kind: "assess", elapsed_seconds: 42.4 } },
    },
    ...overrides,
  };
}

const noAttention = { rubrics: [], flagged: [], failed_jobs: [], parse_failed: [] };

function renderDashboard(role = "admin") {
  vi.spyOn(auth, "useAuth").mockReturnValue({
    user: { id: 1, role, full_name: "Sara Khan" },
  } as ReturnType<typeof auth.useAuth>);
  return render(
    <MemoryRouter>
      <DashboardProvider enabled>
        <Dashboard />
      </DashboardProvider>
    </MemoryRouter>
  );
}

const mock = () => api.dashboard as unknown as ReturnType<typeof vi.fn>;
const attentionSection = async () =>
  (await screen.findByRole("heading", { name: "Needs attention" })).closest("section") as HTMLElement;

beforeEach(() => vi.spyOn(api, "dashboard").mockResolvedValue(dashboard()));
afterEach(() => {
  vi.restoreAllMocks();
  vi.useRealTimers();
});

describe("Dashboard header", () => {
  it("greets the user by first name with the date and how many things need attention", async () => {
    vi.useFakeTimers({ toFake: ["Date"], now: new Date(2026, 10, 8, 15, 0) });
    renderDashboard();
    expect(await screen.findByRole("heading", { level: 1, name: "Good afternoon, Sara" })).toBeInTheDocument();
    expect(screen.getByText(/Sunday 8 November · 4 things need your attention/)).toBeInTheDocument();
  });

  it("offers New job and the activity log, both under /app", async () => {
    renderDashboard();
    expect(await screen.findByRole("link", { name: "New job" })).toHaveAttribute("href", "/app/jobs/new");
    expect(screen.getByRole("link", { name: "Activity log" })).toHaveAttribute("href", "/app/activity");
  });
});

describe("Dashboard figures", () => {
  it("shows the real numbers from the response, each linking to its page", async () => {
    renderDashboard();
    const figures = await screen.findByRole("region", { name: "Key figures" });
    const open = within(figures).getByRole("link", { name: /Open jobs/ });
    expect(open).toHaveTextContent("2");
    expect(open).toHaveTextContent("None close this week");
    expect(open).toHaveAttribute("href", "/app/jobs");
    const applications = within(figures).getByRole("link", { name: /Applications/ });
    expect(applications).toHaveTextContent("15");
    expect(applications).toHaveTextContent("5 screened, waiting for a decision");
    expect(within(figures).getByRole("link", { name: /Suggested candidates/ })).toHaveTextContent("2");
    expect(within(figures).getByRole("link", { name: /Review requests/ })).toHaveAttribute("href", "/app/reviews");
  });

  it("counts jobs that close within a week", async () => {
    const data = dashboard();
    data.jobs[0] = { ...data.jobs[0], days_until_closing: 3 };
    mock().mockResolvedValue(data);
    renderDashboard();
    expect(await screen.findByText("1 closing this week")).toBeInTheDocument();
  });

  it("sums the pipeline across the open jobs", async () => {
    renderDashboard();
    const pipeline = (await screen.findByRole("heading", { name: "Pipeline by stage" })).closest("section") as HTMLElement;
    const count = (label: string) =>
      within(within(pipeline).getByText(label).closest("li") as HTMLElement).getAllByText(/^\d+$/)[0];
    expect(count("Applied")).toHaveTextContent("2");
    expect(count("Screened")).toHaveTextContent("5");
    expect(count("Shortlisted")).toHaveTextContent("1");
    expect(count("Later stages")).toHaveTextContent("4");
    expect(count("Rejected")).toHaveTextContent("3");
  });
});

describe("Open jobs", () => {
  it("shows a card per open job with stage counts, suggestions and days until closing", async () => {
    renderDashboard();
    const card = await screen.findByRole("article", { name: "Lecturer in Computing" });
    expect(within(card).getByText(/Closes in 9 days/)).toBeInTheDocument();
    expect(within(card).getByTestId("count-7-screened")).toHaveTextContent("5");
    expect(within(card).getByTestId("count-7-rejected")).toHaveTextContent("3");
    expect(within(card).getByText(/2 candidates to decide/)).toBeInTheDocument();
    expect(within(card).getByRole("link", { name: "Lecturer in Computing" })).toHaveAttribute(
      "href",
      "/app/jobs/7/board"
    );
    expect(within(card).getByRole("link", { name: "Board" })).toHaveAttribute("href", "/app/jobs/7/board");
    expect(within(card).getByRole("link", { name: "Ranking" })).toHaveAttribute("href", "/app/jobs/7?tab=ranking");
    const other = screen.getByRole("article", { name: "Lab Assistant" });
    expect(within(other).getByText("No closing date")).toBeInTheDocument();
    expect(within(other).getByText(/No suggested candidates/)).toBeInTheDocument();
  });

  it("labels the stage counts in words and lets them wrap two by two instead of squeezing four columns", async () => {
    renderDashboard();
    const card = await screen.findByRole("article", { name: "Lecturer in Computing" });
    const counts = within(card).getByTestId("counts-7");
    expect(within(counts).getAllByRole("term").map((t) => t.textContent)).toEqual(["Applied", "Screened", "Shortlisted", "Rejected"]);
    expect(counts.className).not.toMatch(/grid-cols-4/);
    expect(counts.className).toMatch(/auto-fit/);
    for (const term of within(counts).getAllByRole("term")) expect(term.className).not.toMatch(/whitespace-nowrap|truncate/);
  });

  it("describes closing dates", () => {
    expect(closingText(null)).toBe("No closing date");
    expect(closingText(0)).toBe("Closes today");
    expect(closingText(1)).toBe("Closes in 1 day");
    expect(closingText(-2)).toBe("Closed 2 days ago");
  });
});

describe("Needs attention", () => {
  it("lists what needs attention, each row linking to its page, and shows references not names", async () => {
    renderDashboard();
    const section = await attentionSection();
    expect(within(section).getByText(/Rubric version 2 is a draft/)).toBeInTheDocument();
    expect(within(section).getByRole("link", { name: /CV-000012/ })).toHaveAttribute("href", "/app/candidates/12");
    expect(within(section).getByText("Must-have gap")).toBeInTheDocument();
    expect(within(section).getByText("Ownership check")).toBeInTheDocument();
    expect(within(section).getByRole("link", { name: /CV-000015/ })).toHaveAttribute("href", "/app/candidates/15");
    expect(within(section).getByText(/Model timed out/)).toBeInTheDocument();
    for (const link of within(section).getAllByRole("link")) expect(link.getAttribute("href")).toMatch(/^\/app/);
  });

  it("lists offers to approve, decisions against the panel, old holds and review requests", async () => {
    const base = { application_id: 21, label: "CV-000021", job_id: 7, job_title: "Lecturer in Computing" };
    const row = {
      ...base,
      outcome: "offer",
      status: "proposed",
      proposed_by: "Rae Recruiter",
      proposed_at: "2026-11-01T09:00:00",
    };
    mock().mockResolvedValue(
      dashboard({
        attention: {
          ...noAttention,
          offers_awaiting_approval: [{ ...row, decision_id: 1, own: false }],
          against_panel: [{ ...row, application_id: 22, label: "CV-000022", decision_id: 2 }],
          old_holds: [{ ...row, application_id: 23, label: "CV-000023", decision_id: 3 }],
          review_requests: [
            { ...base, application_id: 24, label: "CV-000024", review_id: 4, created_at: "2026-11-02", has_message: false },
          ],
        },
      })
    );
    renderDashboard("admin");
    const section = await attentionSection();
    expect(within(section).getByRole("link", { name: /Offer for CV-000021/ })).toHaveAttribute("href", "/app/approvals");
    expect(within(section).getByText("Against panel")).toBeInTheDocument();
    expect(within(section).getByRole("link", { name: /CV-000022/ })).toHaveAttribute(
      "href",
      "/app/candidates/22?tab=decision"
    );
    expect(within(section).getByText("On hold over a week")).toBeInTheDocument();
    expect(within(section).getByRole("link", { name: /CV-000024/ })).toHaveAttribute("href", "/app/reviews");
    expect(within(section).queryByText("Nothing needs attention.")).not.toBeInTheDocument();
  });

  it("shows admins the jobs with fairness flags, linked to the report", async () => {
    mock().mockResolvedValue(
      dashboard({
        attention: {
          ...noAttention,
          fairness_flags: [{ job_id: 9, job_title: "Demo job", flag_count: 2, attributes: ["Gender"] }],
        },
      })
    );
    renderDashboard("admin");
    const section = await attentionSection();
    expect(within(section).getByRole("link", { name: /Demo job/ })).toHaveAttribute("href", "/app/fairness?job=9");
    expect(within(section).getByText(/2 flags in the fairness report \(Gender\)/)).toBeInTheDocument();
  });

  it("lets an admin retry a failed job", async () => {
    vi.spyOn(api, "retryJob").mockResolvedValue({ id: 31, status: "queued" });
    renderDashboard("admin");
    await userEvent.setup().click(await screen.findByRole("button", { name: "Retry" }));
    await waitFor(() => expect(api.retryJob).toHaveBeenCalledWith(31));
  });

  it("shows the error when a retry fails", async () => {
    vi.spyOn(api, "retryJob").mockRejectedValue(new Error("Already queued"));
    renderDashboard("admin");
    await userEvent.setup().click(await screen.findByRole("button", { name: "Retry" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Already queued");
  });

  it("offers no retry to a recruiter", async () => {
    renderDashboard("recruiter");
    await screen.findByText(/Model timed out/);
    expect(screen.queryByRole("button", { name: "Retry" })).not.toBeInTheDocument();
    expect(screen.getByText(/an admin can retry it/)).toBeInTheDocument();
  });

  it("says so when nothing needs attention", async () => {
    mock().mockResolvedValue(dashboard({ attention: noAttention }));
    renderDashboard();
    expect(await screen.findByText("Nothing needs attention.")).toBeInTheDocument();
    expect(screen.getByText(/nothing needs your attention/)).toBeInTheDocument();
  });
});

describe("Local model", () => {
  it("shows the running job and counts by kind", async () => {
    renderDashboard();
    const panel = (await screen.findByRole("heading", { name: "Local model" })).closest("section") as HTMLElement;
    expect(within(panel).getByText("Busy, 3 jobs queued")).toBeInTheDocument();
    expect(within(panel).getByText(/Running: Assessing a CV \(42 s\)/)).toBeInTheDocument();
    const row = within(panel).getByRole("row", { name: /Assessing a CV/ });
    expect(within(row).getAllByRole("cell").map((c) => c.textContent)).toEqual(["2", "1", "4", "1"]);
  });
});

describe("Dashboard states", () => {
  it("shows a loading skeleton, announced once, until the data arrives", async () => {
    let resolve: (value: DashboardData) => void = () => undefined;
    mock().mockReturnValue(new Promise((r) => (resolve = r)));
    renderDashboard();
    expect(screen.getByRole("status", { name: "Loading the dashboard" })).toBeInTheDocument();
    resolve(dashboard());
    expect(await screen.findByRole("heading", { name: "Open jobs" })).toBeInTheDocument();
    expect(screen.queryByRole("status", { name: "Loading the dashboard" })).not.toBeInTheDocument();
  });

  it("shows an error with a Try again button that asks again", async () => {
    mock().mockRejectedValueOnce(new Error("Server is down")).mockResolvedValue(dashboard());
    renderDashboard();
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("The dashboard could not be loaded");
    expect(alert).toHaveTextContent("Server is down");
    await userEvent.setup().click(within(alert).getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("heading", { name: "Open jobs" })).toBeInTheDocument();
    expect(mock()).toHaveBeenCalledTimes(2);
  });

  it("shows the loading skeleton at once while Try again runs", async () => {
    let resolve: (value: DashboardData) => void = () => {};
    mock()
      .mockRejectedValueOnce(new Error("Server is down"))
      .mockReturnValueOnce(new Promise<DashboardData>((r) => (resolve = r)));
    renderDashboard();
    const alert = await screen.findByRole("alert");
    await userEvent.setup().click(within(alert).getByRole("button", { name: "Try again" }));
    expect(screen.getByRole("status", { name: "Loading the dashboard" })).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    resolve(dashboard());
    expect(await screen.findByRole("heading", { name: "Open jobs" })).toBeInTheDocument();
  });

  it("shows an empty state with a New job button on a new install", async () => {
    mock().mockResolvedValue(dashboard({ jobs: [], attention: noAttention }));
    renderDashboard();
    expect(await screen.findByRole("heading", { name: "No jobs yet" })).toBeInTheDocument();
    const links = screen.getAllByRole("link", { name: "New job" });
    expect(links.at(-1)).toHaveAttribute("href", "/app/jobs/new");
    expect(screen.queryByRole("region", { name: "Key figures" })).not.toBeInTheDocument();
  });

  it("still shows the page when there are no open jobs but something needs attention", async () => {
    mock().mockResolvedValue(dashboard({ jobs: [] }));
    renderDashboard();
    expect(await screen.findByRole("heading", { name: "No open jobs" })).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Key figures" })).toBeInTheDocument();
  });
});

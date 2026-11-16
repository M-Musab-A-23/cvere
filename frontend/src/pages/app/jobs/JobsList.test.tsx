import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../../../api.js";
import { renderPage, signInAs } from "../testing";
import JobsList from "./JobsList";
import { countByStatus, filterJobs } from "./jobsFilter";
import type { Job } from "./types";

const job = (id: number, title: string, status: Job["status"], extra: Partial<Job> = {}): Job => ({
  id,
  title,
  description: "Build things.",
  department: "Engineering",
  location: "Islamabad",
  employment_type: "full_time",
  status,
  closes_at: null,
  created_at: "2026-11-01T09:00:00",
  published_at: status === "draft" ? null : "2026-11-02T09:00:00",
  application_count: id * 2,
  shortlist_target: 5,
  ...extra,
});

const JOBS = [job(1, "Backend Engineer", "open"), job(2, "Data Analyst", "draft"), job(3, "Frontend Engineer", "closed")];

const show = () => renderPage(<JobsList />, { path: "/app/jobs" });

afterEach(() => vi.restoreAllMocks());

describe("jobsFilter", () => {
  it("filters by status and by title, ignoring case and keeping the order", () => {
    expect(filterJobs(JOBS, "all", "").map((j) => j.id)).toEqual([1, 2, 3]);
    expect(filterJobs(JOBS, "draft", "").map((j) => j.id)).toEqual([2]);
    expect(filterJobs(JOBS, "all", "ENGINEER").map((j) => j.id)).toEqual([1, 3]);
    expect(filterJobs(JOBS, "open", "engineer").map((j) => j.id)).toEqual([1]);
  });

  it("counts the jobs of each status", () => {
    expect(countByStatus(JOBS)).toEqual({ all: 3, draft: 1, open: 1, closed: 1 });
  });
});

describe("JobsList", () => {
  it("shows a skeleton while loading", () => {
    signInAs("recruiter");
    vi.spyOn(api, "jobs").mockReturnValue(new Promise(() => undefined));
    show();
    expect(screen.getByRole("status", { name: "Loading jobs" })).toBeInTheDocument();
  });

  it("shows an error, and loading again at once on retry", async () => {
    signInAs("recruiter");
    const spy = vi.spyOn(api, "jobs").mockRejectedValueOnce(new Error("Server down"));
    const user = userEvent.setup();
    show();
    expect(await screen.findByText("Server down")).toBeInTheDocument();
    spy.mockReturnValue(new Promise(() => undefined));
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(screen.getByRole("status", { name: "Loading jobs" })).toBeInTheDocument();
  });

  it("offers a new job when there are none", async () => {
    signInAs("recruiter");
    vi.spyOn(api, "jobs").mockResolvedValue([] as never);
    show();
    expect(await screen.findByText("No jobs yet")).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "New job" }).length).toBeGreaterThan(0);
  });

  it("lists the jobs with status, applicants, dates and links to the job and its board", async () => {
    signInAs("recruiter");
    vi.spyOn(api, "jobs").mockResolvedValue(JOBS as never);
    show();
    expect(await screen.findByRole("heading", { level: 1, name: "Jobs" })).toBeInTheDocument();
    const table = await screen.findByRole("table", { name: "Jobs" });
    const rows = within(table).getAllByRole("row");
    expect(rows).toHaveLength(4);
    expect(within(rows[1]).getByRole("link", { name: "Backend Engineer" })).toHaveAttribute("href", "/app/jobs/1");
    expect(within(rows[1]).getByText("Open")).toBeInTheDocument();
    expect(within(rows[1]).getByText("2")).toBeInTheDocument();
    expect(within(rows[1]).getByRole("link", { name: "Pipeline board for Backend Engineer" })).toHaveAttribute("href", "/app/jobs/1/board");
    expect(within(rows[2]).getByText("Not yet")).toBeInTheDocument();
  });

  it("filters by status with the segmented control", async () => {
    signInAs("recruiter");
    vi.spyOn(api, "jobs").mockResolvedValue(JOBS as never);
    const user = userEvent.setup();
    show();
    await screen.findByRole("table", { name: "Jobs" });
    await user.click(screen.getByRole("radio", { name: "Draft (1)" }));
    const rows = within(screen.getByRole("table", { name: "Jobs" })).getAllByRole("row");
    expect(rows).toHaveLength(2);
    expect(rows[1]).toHaveTextContent("Data Analyst");
  });

  it("searches by title and says when nothing matches", async () => {
    signInAs("recruiter");
    vi.spyOn(api, "jobs").mockResolvedValue(JOBS as never);
    const user = userEvent.setup();
    show();
    await screen.findByRole("table", { name: "Jobs" });
    await user.type(screen.getByRole("searchbox", { name: "Search jobs by title" }), "frontend");
    expect(within(screen.getByRole("table", { name: "Jobs" })).getAllByRole("row")).toHaveLength(2);
    await user.type(screen.getByRole("searchbox", { name: "Search jobs by title" }), "xyz");
    expect(screen.getByText("No jobs match")).toBeInTheDocument();
  });

  it("gives an interviewer no new job button and no board links", async () => {
    signInAs("interviewer");
    vi.spyOn(api, "jobs").mockResolvedValue([JOBS[0]] as never);
    show();
    await screen.findByRole("table", { name: "Jobs" });
    expect(screen.queryByRole("link", { name: "New job" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Pipeline board/ })).not.toBeInTheDocument();
  });
});

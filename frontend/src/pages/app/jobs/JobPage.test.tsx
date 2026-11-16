import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../../../api.js";
import { renderPage, signInAs } from "../testing";
import JobPage from "./JobPage";
import { STAFF_JOB_TABS, resolveJobTab } from "./jobTabs";

const JOB = {
  id: 1,
  title: "Lecturer",
  description: "Teach.\nMark papers.",
  department: "Computing",
  location: "Islamabad",
  employment_type: "full_time",
  status: "draft",
  closes_at: null,
  created_at: "2026-11-01T00:00:00",
  published_at: null,
  application_count: 0,
  shortlist_target: 5,
};

const show = (path = "/app/jobs/1") => renderPage(<JobPage />, { path, pattern: "/app/jobs/:jobId" });
const tab = (name: string) => screen.getByRole("tab", { name });

beforeEach(() => {
  vi.spyOn(api, "job").mockResolvedValue(JOB as never);
  vi.spyOn(api, "rubrics").mockResolvedValue([] as never);
  vi.spyOn(api, "rubric").mockResolvedValue(null as never);
  vi.spyOn(api, "jobApplications").mockResolvedValue([] as never);
  vi.spyOn(api, "ranking").mockReturnValue(new Promise(() => undefined));
  vi.spyOn(api, "interviewPlan").mockReturnValue(new Promise(() => undefined));
  vi.spyOn(api, "jobInterviewers").mockReturnValue(new Promise(() => undefined));
});
afterEach(() => vi.restoreAllMocks());

describe("resolveJobTab", () => {
  it("falls back to the first tab for a missing or unknown name", () => {
    expect(resolveJobTab(STAFF_JOB_TABS, null)).toBe("overview");
    expect(resolveJobTab(STAFF_JOB_TABS, "nonsense")).toBe("overview");
    expect(resolveJobTab(STAFF_JOB_TABS, "ranking")).toBe("ranking");
  });
});

describe("JobPage", () => {
  it("shows a skeleton while loading, then the job", async () => {
    signInAs("recruiter");
    show();
    expect(screen.getByRole("status", { name: "Loading the job" })).toBeInTheDocument();
    expect(await screen.findByRole("heading", { level: 1, name: "Lecturer" })).toBeInTheDocument();
    expect(screen.getByText("Computing · Islamabad · Full time")).toBeInTheDocument();
  });

  it("shows an error and loads again at once on retry", async () => {
    signInAs("recruiter");
    const spy = vi.spyOn(api, "job").mockRejectedValueOnce(new Error("No such job"));
    const user = userEvent.setup();
    show();
    expect(await screen.findByText("No such job")).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1, name: "Job not available" })).toBeInTheDocument();
    spy.mockReturnValue(new Promise(() => undefined));
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(screen.getByRole("status", { name: "Loading the job" })).toBeInTheDocument();
  });

  it("gives staff every tab, the board link and job actions", async () => {
    signInAs("recruiter");
    show();
    await screen.findByRole("heading", { level: 1, name: "Lecturer" });
    expect(screen.getAllByRole("tab").map((t) => t.textContent)).toEqual(["Overview", "Rubric", "Applications", "Ranking", "Interviews"]);
    expect(screen.getByRole("link", { name: "Pipeline board" })).toHaveAttribute("href", "/app/jobs/1/board");
    expect(screen.getByRole("button", { name: "Publish" })).toBeInTheDocument();
  });

  it("gives an interviewer the applications only: no rubric, ranking, board or job actions", async () => {
    signInAs("interviewer");
    show();
    await screen.findByRole("heading", { level: 1, name: "Lecturer" });
    expect(screen.getAllByRole("tab").map((t) => t.textContent)).toEqual(["Applications"]);
    expect(screen.queryByRole("link", { name: "Pipeline board" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Publish" })).not.toBeInTheDocument();
    expect(api.rubrics).not.toHaveBeenCalled();
  });

  it("switches tabs with the mouse and keeps the tab in the URL", async () => {
    signInAs("recruiter");
    const user = userEvent.setup();
    show();
    await screen.findByRole("heading", { level: 1, name: "Lecturer" });
    await user.click(tab("Applications"));
    expect(tab("Applications")).toHaveAttribute("aria-selected", "true");
    expect(screen.getByTestId("where")).toHaveTextContent("/app/jobs/1?tab=applications");
    await user.click(tab("Overview"));
    expect(screen.getByTestId("where")).toHaveTextContent(/^\/app\/jobs\/1$/);
  });

  it("switches tabs with the arrow keys", async () => {
    signInAs("recruiter");
    const user = userEvent.setup();
    show();
    await screen.findByRole("heading", { level: 1, name: "Lecturer" });
    tab("Overview").focus();
    await user.keyboard("{ArrowRight}");
    expect(tab("Rubric")).toHaveAttribute("aria-selected", "true");
    expect(tab("Rubric")).toHaveFocus();
    await user.keyboard("{ArrowLeft}{ArrowLeft}");
    expect(tab("Interviews")).toHaveAttribute("aria-selected", "true");
  });

  it("opens the tab named in the URL, and the first tab for an unknown one", async () => {
    signInAs("recruiter");
    show("/app/jobs/1?tab=ranking");
    await screen.findByRole("heading", { level: 1, name: "Lecturer" });
    expect(tab("Ranking")).toHaveAttribute("aria-selected", "true");
  });

  it("falls back to Overview for an unknown tab", async () => {
    signInAs("recruiter");
    show("/app/jobs/1?tab=nonsense");
    await screen.findByRole("heading", { level: 1, name: "Lecturer" });
    expect(tab("Overview")).toHaveAttribute("aria-selected", "true");
  });

  it("blocks publishing until a rubric is approved, and says why", async () => {
    signInAs("recruiter");
    show();
    await screen.findByRole("heading", { level: 1, name: "Lecturer" });
    expect(screen.getByRole("button", { name: "Publish" })).toBeDisabled();
    expect(screen.getByText("Publishing is blocked until a rubric is approved")).toBeInTheDocument();
  });

  it("publishes once a rubric is approved", async () => {
    signInAs("recruiter");
    vi.spyOn(api, "rubrics").mockResolvedValue([{ id: 3, version: 1, status: "approved" }] as never);
    vi.spyOn(api, "publishJob").mockResolvedValue({} as never);
    const user = userEvent.setup();
    show();
    const publish = await screen.findByRole("button", { name: "Publish" });
    await waitFor(() => expect(publish).toBeEnabled());
    expect(screen.queryByText("Publishing is blocked until a rubric is approved")).not.toBeInTheDocument();
    await user.click(publish);
    await waitFor(() => expect(api.publishJob).toHaveBeenCalledWith(1));
    expect(await screen.findByText("The job is published")).toBeInTheDocument();
  });

  it("asks before closing an open job", async () => {
    signInAs("recruiter");
    vi.spyOn(api, "job").mockResolvedValue({ ...JOB, status: "open" } as never);
    vi.spyOn(api, "closeJob").mockResolvedValue({} as never);
    const user = userEvent.setup();
    show();
    await user.click(await screen.findByRole("button", { name: "Close job" }));
    expect(api.closeJob).not.toHaveBeenCalled();
    const dialog = screen.getByRole("dialog", { name: "Close this job" });
    await user.click(within(dialog).getByRole("button", { name: "Close job" }));
    await waitFor(() => expect(api.closeJob).toHaveBeenCalledWith(1));
  });

  it("edits a draft's details", async () => {
    signInAs("recruiter");
    vi.spyOn(api, "updateJob").mockResolvedValue({} as never);
    const user = userEvent.setup();
    show();
    await user.click(await screen.findByRole("button", { name: "Edit" }));
    await user.clear(screen.getByLabelText("Title"));
    await user.type(screen.getByLabelText("Title"), "Senior lecturer");
    await user.click(screen.getByRole("button", { name: "Save changes" }));
    await waitFor(() => expect(api.updateJob).toHaveBeenCalledWith(1, expect.objectContaining({ title: "Senior lecturer" })));
  });
});

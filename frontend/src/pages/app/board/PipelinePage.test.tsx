import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useParams } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../../../api.js";
import * as auth from "../../../auth/AuthContext.jsx";
import PipelinePage from "./PipelinePage";
import type { JobSummary } from "./types";

function job(id: number, status: JobSummary["status"], published: string | null): JobSummary {
  return { id, title: `Job ${id}`, status, created_at: "2026-01-01T00:00:00", published_at: published };
}

const jobsMock = () => api.jobs as unknown as ReturnType<typeof vi.fn>;

function BoardStub() {
  return <p>Board of job {useParams().jobId}</p>;
}

function renderPage(role = "recruiter") {
  vi.spyOn(auth, "useAuth").mockReturnValue({ user: { id: 1, role } } as ReturnType<typeof auth.useAuth>);
  return render(
    <MemoryRouter initialEntries={["/app/pipeline"]}>
      <Routes>
        <Route path="/app/pipeline" element={<PipelinePage />} />
        <Route path="/app/jobs/:jobId/board" element={<BoardStub />} />
        <Route path="/app/jobs/new" element={<p>New job form</p>} />
      </Routes>
    </MemoryRouter>
  );
}

beforeEach(() => {
  vi.spyOn(api, "jobs").mockResolvedValue([]);
});
afterEach(() => vi.restoreAllMocks());

describe("PipelinePage", () => {
  it("shows a loading state first", () => {
    jobsMock().mockReturnValue(new Promise(() => {}));
    renderPage();
    expect(screen.getByRole("status", { name: "Loading the pipeline" })).toBeInTheDocument();
  });

  it("redirects to the board of the most recently published open job", async () => {
    jobsMock().mockResolvedValue([
      job(1, "open", "2026-03-01T00:00:00"),
      job(2, "closed", "2026-06-01T00:00:00"),
      job(3, "open", "2026-05-01T00:00:00"),
    ]);
    renderPage();
    expect(await screen.findByText("Board of job 3")).toBeInTheDocument();
  });

  it("shows the empty state with a New job button when nothing is open", async () => {
    jobsMock().mockResolvedValue([job(1, "draft", null), job(2, "closed", "2026-06-01T00:00:00")]);
    renderPage();
    expect(await screen.findByRole("heading", { name: "No open jobs" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "New job" })).toHaveAttribute("href", "/app/jobs/new");
  });

  it("offers no New job button to a role that cannot create jobs", async () => {
    renderPage("interviewer");
    expect(await screen.findByRole("heading", { name: "No open jobs" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "New job" })).not.toBeInTheDocument();
  });

  it("shows the loading state at once when Try again is pressed", async () => {
    let resolve: (jobs: JobSummary[]) => void = () => {};
    jobsMock()
      .mockRejectedValueOnce(new Error("Server is down"))
      .mockReturnValueOnce(new Promise<JobSummary[]>((r) => (resolve = r)));
    renderPage();
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Server is down");
    await userEvent.setup().click(within(alert).getByRole("button", { name: "Try again" }));
    expect(screen.getByRole("status", { name: "Loading the pipeline" })).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    resolve([job(4, "open", "2026-05-01T00:00:00")]);
    expect(await screen.findByText("Board of job 4")).toBeInTheDocument();
  });
});

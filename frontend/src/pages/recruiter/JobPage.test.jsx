import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../../api.js";
import * as auth from "../../auth/AuthContext.jsx";
import JobPage from "./JobPage.jsx";
import JobsList from "./JobsList.jsx";

const JOB = { id: 1, title: "Lecturer", description: "Teach.", status: "open", employment_type: "full_time" };

function renderAs(role, element, path) {
  vi.spyOn(auth, "useAuth").mockReturnValue({ user: { id: 1, role, full_name: "Sam" } });
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/recruiter/jobs" element={element} />
        <Route path="/recruiter/jobs/:jobId" element={element} />
      </Routes>
    </MemoryRouter>
  );
}

beforeEach(() => {
  vi.spyOn(api, "job").mockResolvedValue(JOB);
  vi.spyOn(api, "jobs").mockResolvedValue([{ ...JOB, application_count: 3, created_at: "2026-11-01T00:00:00" }]);
  vi.spyOn(api, "jobApplications").mockResolvedValue([]);
  vi.spyOn(api, "rubrics").mockResolvedValue([]);
});
afterEach(() => vi.restoreAllMocks());

describe("what each role sees of a job", () => {
  it("an interviewer gets the applications only: no rubric, ranking, board or job actions", async () => {
    renderAs("interviewer", <JobPage />, "/recruiter/jobs/1");
    expect(await screen.findByRole("heading", { name: "Lecturer" })).toBeInTheDocument();
    expect(screen.getAllByRole("tab").map((t) => t.textContent)).toEqual(["Applications"]);
    expect(screen.queryByRole("link", { name: "Pipeline board" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Close job" })).not.toBeInTheDocument();
    expect(api.rubrics).not.toHaveBeenCalled();
  });

  it("a recruiter gets the rubric, applications, ranking and interviews tabs, the board link and job actions", async () => {
    renderAs("recruiter", <JobPage />, "/recruiter/jobs/1");
    expect(await screen.findByRole("heading", { name: "Lecturer" })).toBeInTheDocument();
    expect(screen.getAllByRole("tab").map((t) => t.textContent)).toEqual(["Job and rubric", "Applications", "Ranking", "Interviews"]);
    expect(screen.getByRole("link", { name: "Pipeline board" })).toHaveAttribute("href", "/recruiter/jobs/1/board");
    expect(screen.getByRole("button", { name: "Close job" })).toBeInTheDocument();
  });

  it("only staff are offered a new job", async () => {
    renderAs("interviewer", <JobsList />, "/recruiter/jobs");
    expect(await screen.findByRole("link", { name: "Lecturer" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "New job" })).not.toBeInTheDocument();
    vi.restoreAllMocks();
  });
});

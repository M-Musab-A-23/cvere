import { render, screen, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../../api.js";
import JobDetail from "./JobDetail";

vi.mock("../../api.js", () => ({ api: { publicJob: vi.fn() }, ApiError: class extends Error {} }));

const JOB = {
  id: 7,
  title: "Backend Engineer",
  department: "Platform",
  location: "Islamabad · hybrid",
  employment_type: "full_time",
  closes_at: "2026-11-30",
  published_at: "2026-11-01T00:00:00",
  retention_days: 180,
  description: "About the role\n\nYou will build APIs.\n\nWhat you need\n\nPython.",
  assessment_criteria: [
    { name: "Python", description: "Server-side Python.", must_have: true },
    { name: "Docker", description: "", must_have: false },
  ],
};

const renderJob = () =>
  render(
    <MemoryRouter initialEntries={["/careers/7"]}>
      <Routes>
        <Route path="/careers/:jobId" element={<JobDetail />} />
      </Routes>
    </MemoryRouter>
  );

describe("JobDetail", () => {
  beforeEach(() => vi.resetAllMocks());

  it("shows the role, its headings, and the criteria with Required and Helpful", async () => {
    vi.mocked(api.publicJob).mockResolvedValue(JOB);
    renderJob();
    expect(await screen.findByRole("heading", { level: 1, name: "Backend Engineer" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "About the role" })).toBeInTheDocument();
    expect(screen.getByText("Closes 30 Nov 2026")).toBeInTheDocument();
    const criteria = screen.getByRole("complementary", { name: "How you will be assessed" });
    const items = within(criteria).getAllByRole("listitem");
    expect(items).toHaveLength(2);
    expect(items[0]).toHaveTextContent("Python");
    expect(items[0]).toHaveTextContent("Required");
    expect(items[1]).toHaveTextContent("Helpful");
    expect(within(criteria).getByRole("link", { name: "Apply for this role" })).toHaveAttribute("href", "/careers/7/apply");
  });

  it("says so when no criteria are published", async () => {
    vi.mocked(api.publicJob).mockResolvedValue({ ...JOB, assessment_criteria: [] });
    renderJob();
    expect(await screen.findByText("No criteria are published for this role.")).toBeInTheDocument();
  });

  it("explains a role that is not open", async () => {
    vi.mocked(api.publicJob).mockRejectedValue(Object.assign(new Error("Job not found"), { status: 404 }));
    renderJob();
    expect(await screen.findByRole("alert")).toHaveTextContent("This position is not open for applications.");
    expect(screen.getByRole("link", { name: /Back to open positions/ })).toHaveAttribute("href", "/careers");
  });
});

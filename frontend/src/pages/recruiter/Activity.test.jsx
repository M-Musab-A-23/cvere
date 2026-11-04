import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../../api.js";
import Activity, { actionLabel } from "./Activity.jsx";

const row = (id, overrides = {}) => ({
  id,
  at: "2026-11-02T09:30:00",
  actor: "Sara Khan",
  actor_email: "sara@example.com",
  action: "candidate_shortlisted",
  text: "Shortlisted by Sara Khan: Strong project work",
  entity_type: "application",
  entity_id: 12,
  job_id: 3,
  job_title: "Lecturer",
  ...overrides,
});

function page(items, overrides = {}) {
  return { items, total: items.length, page: 1, page_size: 50, pages: 1, ...overrides };
}

beforeEach(() => {
  vi.spyOn(api, "activity").mockResolvedValue(
    page([row(2), row(1, { action: "job_created", text: "Job created by Sara Khan", entity_type: "job", entity_id: 3 })])
  );
  vi.spyOn(api, "activityFilters").mockResolvedValue({
    actions: ["candidate_shortlisted", "job_created"],
    actors: [
      { id: 5, name: "Sara Khan", email: "sara@example.com" },
      { id: 6, name: "Omar Ali", email: "omar@example.com" },
    ],
  });
  vi.spyOn(api, "jobs").mockResolvedValue([{ id: 3, title: "Lecturer" }]);
});
afterEach(() => vi.restoreAllMocks());

function renderActivity() {
  return render(
    <MemoryRouter>
      <Activity />
    </MemoryRouter>
  );
}

describe("Activity", () => {
  it("lists the entries as sentences with links to what they are about", async () => {
    renderActivity();
    expect(await screen.findByText("Shortlisted by Sara Khan: Strong project work")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "CV-000012" })).toHaveAttribute("href", "/recruiter/applications/12");
    expect(screen.getByRole("link", { name: "Lecturer" })).toHaveAttribute("href", "/recruiter/jobs/3");
    expect(screen.getByText("2 entries")).toBeInTheDocument();
  });

  it("applies the filters when asked, and goes back to the first page", async () => {
    const user = userEvent.setup();
    renderActivity();
    await screen.findByText("2 entries");
    await user.selectOptions(screen.getByLabelText("Who"), "Omar Ali");
    await user.selectOptions(screen.getByLabelText("Action"), "Job created");
    await user.selectOptions(screen.getByLabelText("Job"), "Lecturer");
    await user.type(screen.getByLabelText("From"), "2026-11-01");
    await user.type(screen.getByLabelText("To"), "2026-11-30");
    expect(api.activity).toHaveBeenCalledTimes(1); // nothing is sent until Apply
    await user.click(screen.getByRole("button", { name: "Apply filters" }));
    await waitFor(() =>
      expect(api.activity).toHaveBeenLastCalledWith({
        actor_id: "6",
        action: "job_created",
        job_id: "3",
        date_from: "2026-11-01",
        date_to: "2026-11-30",
        page: 1,
        page_size: 50,
      })
    );
  });

  it("pages through the log", async () => {
    api.activity.mockResolvedValue(page([row(1)], { total: 120, pages: 3 }));
    const user = userEvent.setup();
    renderActivity();
    await screen.findByText("Page 1 of 3");
    expect(screen.getByRole("button", { name: "Previous" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Next" }));
    await waitFor(() => expect(api.activity).toHaveBeenLastCalledWith(expect.objectContaining({ page: 2 })));
  });

  it("exports the filtered rows as CSV", async () => {
    const user = userEvent.setup();
    renderActivity();
    expect(await screen.findByRole("link", { name: "Export CSV" })).toHaveAttribute("href", "/api/activity/export.csv");
    await user.selectOptions(screen.getByLabelText("Action"), "Job created");
    await user.click(screen.getByRole("button", { name: "Apply filters" }));
    await waitFor(() =>
      expect(screen.getByRole("link", { name: "Export CSV" })).toHaveAttribute(
        "href",
        "/api/activity/export.csv?action=job_created"
      )
    );
  });

  it("warns about a start date after the end date and will not apply it", async () => {
    const user = userEvent.setup();
    renderActivity();
    await screen.findByText("2 entries");
    await user.type(screen.getByLabelText("From"), "2026-11-20");
    await user.type(screen.getByLabelText("To"), "2026-11-01");
    expect(screen.getByText(/start date is after the end date/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Apply filters" })).toBeDisabled();
  });

  it("says when nothing matches", async () => {
    api.activity.mockResolvedValue(page([], { total: 0 }));
    renderActivity();
    expect(await screen.findByText("Nothing matches these filters.")).toBeInTheDocument();
    expect(within(screen.getByRole("navigation", { name: "Pages" })).getByText("Page 1 of 1")).toBeInTheDocument();
  });

  it("makes readable labels", () => {
    expect(actionLabel("candidate_shortlisted")).toBe("Candidate shortlisted");
  });
});

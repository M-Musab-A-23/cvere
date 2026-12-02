import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../../../api.js";
import { renderPage, signInAs } from "../testing";
import Activity from "./Activity";
import { actionLabel, rangeProblem } from "./activityFilters";

const row = (id: number, overrides = {}) => ({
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

const page = (items: unknown[], overrides = {}) => ({ items, total: items.length, page: 1, page_size: 50, pages: 1, ...overrides });

let activity: ReturnType<typeof vi.spyOn>;

beforeEach(() => {
  signInAs("recruiter");
  activity = vi
    .spyOn(api, "activity")
    .mockResolvedValue(page([row(2), row(1, { action: "job_created", text: "Job created by Sara Khan", entity_type: "job", entity_id: 3 })]) as never);
  vi.spyOn(api, "activityFilters").mockResolvedValue({
    actions: ["candidate_shortlisted", "job_created"],
    actors: [
      { id: 5, name: "Sara Khan", email: "sara@example.com" },
      { id: 6, name: "Omar Ali", email: "omar@example.com" },
    ],
  } as never);
  vi.spyOn(api, "jobs").mockResolvedValue([{ id: 3, title: "Lecturer" }] as never);
});
afterEach(() => vi.restoreAllMocks());

const show = () => renderPage(<Activity />, { path: "/app/activity" });

describe("activity helpers", () => {
  it("makes readable labels and checks the date range", () => {
    expect(actionLabel("candidate_shortlisted")).toBe("Candidate shortlisted");
    expect(rangeProblem({ date_from: "2026-11-20", date_to: "2026-11-01" })).toMatch(/start date is after/);
    expect(rangeProblem({ date_from: "2026-11-01", date_to: "" })).toBeNull();
  });
});

describe("Activity", () => {
  it("shows a skeleton while loading", () => {
    activity.mockReturnValue(new Promise(() => undefined));
    show();
    expect(screen.getByRole("status", { name: "Loading the activity log" })).toBeInTheDocument();
  });

  it("shows an error and loads again at once on retry", async () => {
    activity.mockRejectedValueOnce(new Error("Boom"));
    const user = userEvent.setup();
    show();
    expect(await screen.findByText("Boom")).toBeInTheDocument();
    activity.mockReturnValue(new Promise(() => undefined));
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(screen.getByRole("status", { name: "Loading the activity log" })).toBeInTheDocument();
  });

  it("lists the entries as sentences with links to what they are about", async () => {
    show();
    expect(await screen.findByText("Shortlisted by Sara Khan: Strong project work")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "CV-000012" })).toHaveAttribute("href", "/app/candidates/12");
    expect(screen.getByRole("link", { name: "Lecturer" })).toHaveAttribute("href", "/app/jobs/3");
    expect(screen.getByText("2 entries")).toBeInTheDocument();
    expect(document.querySelector("time")?.getAttribute("title")).not.toBe("");
  });

  it("gives every filter a visible label and keeps the date fields wide enough for a whole date", async () => {
    show();
    const form = await screen.findByRole("form", { name: "Filter the activity log" });
    for (const name of ["Who", "Action", "Job", "From", "To"]) expect(screen.getByLabelText(name)).toBeInTheDocument();
    expect(screen.getByLabelText("From")).toHaveAttribute("type", "date");
    expect(form.className).toMatch(/repeat\(2,minmax\(9\.5rem,1fr\)\)/);
  });

  it("marks an identity reveal so it is clearly visible", async () => {
    activity.mockResolvedValue(page([row(9, { action: "identity_revealed", text: "Identity shown to Sara Khan" })]) as never);
    show();
    const entry = (await screen.findByText("Identity shown to Sara Khan")).closest("tr") as HTMLElement;
    expect(entry).toHaveAttribute("data-action", "identity_revealed");
    expect(within(entry).getByText("Identity revealed")).toBeInTheDocument();
  });

  it("applies the filters when asked, and goes back to the first page", async () => {
    const user = userEvent.setup();
    show();
    await screen.findByText("2 entries");
    await user.selectOptions(screen.getByLabelText("Who"), "Omar Ali");
    await user.selectOptions(screen.getByLabelText("Action"), "Job created");
    await user.selectOptions(screen.getByLabelText("Job"), "Lecturer");
    await user.type(screen.getByLabelText("From"), "2026-11-01");
    await user.type(screen.getByLabelText("To"), "2026-11-30");
    expect(activity).toHaveBeenCalledTimes(1);
    await user.click(screen.getByRole("button", { name: "Apply filters" }));
    await waitFor(() =>
      expect(activity).toHaveBeenLastCalledWith({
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
    activity.mockResolvedValue(page([row(1)], { total: 120, pages: 3 }) as never);
    const user = userEvent.setup();
    show();
    await screen.findByText("Page 1 of 3");
    expect(screen.getByRole("button", { name: "Previous" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Next" }));
    await waitFor(() => expect(activity).toHaveBeenLastCalledWith(expect.objectContaining({ page: 2 })));
  });

  it("exports the filtered rows as CSV", async () => {
    const user = userEvent.setup();
    show();
    expect(await screen.findByRole("link", { name: "Export CSV" })).toHaveAttribute("href", "/api/activity/export.csv");
    await user.selectOptions(screen.getByLabelText("Action"), "Job created");
    await user.click(screen.getByRole("button", { name: "Apply filters" }));
    await waitFor(() => expect(screen.getByRole("link", { name: "Export CSV" })).toHaveAttribute("href", "/api/activity/export.csv?action=job_created"));
  });

  it("warns about a start date after the end date and will not apply it", async () => {
    const user = userEvent.setup();
    show();
    await screen.findByText("2 entries");
    await user.type(screen.getByLabelText("From"), "2026-11-20");
    await user.type(screen.getByLabelText("To"), "2026-11-01");
    expect(screen.getAllByText(/start date is after the end date/).length).toBeGreaterThan(0);
    expect(screen.getByRole("button", { name: "Apply filters" })).toBeDisabled();
  });

  it("says when nothing matches and offers to clear the filters", async () => {
    const user = userEvent.setup();
    show();
    await screen.findByText("2 entries");
    activity.mockResolvedValue(page([], { total: 0 }) as never);
    await user.selectOptions(screen.getByLabelText("Action"), "Job created");
    await user.click(screen.getByRole("button", { name: "Apply filters" }));
    expect(await screen.findByText("Nothing matches these filters")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Clear filters" })).toBeInTheDocument();
  });
});

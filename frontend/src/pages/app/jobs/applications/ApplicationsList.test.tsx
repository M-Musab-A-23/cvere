import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../../../../api.js";
import { ToastProvider } from "../../../../components/ui/Toast";
import { ApplicationsList } from "./ApplicationsList";
import { DEFAULT_SORT, nextSort, sortApplications, sortByFit, type ApplicationRow } from "./sortApplications";

const row = (id: number, extra: Partial<ApplicationRow> & { candidate_name?: string; email?: string } = {}) => ({
  id,
  candidate_name: `Person ${id}`,
  email: `person${id}@example.com`,
  created_at: `2026-11-0${id}T09:00:00`,
  stage: "screened",
  parse_status: "parsed",
  assessment_status: "done",
  overall_fit: 3,
  coverage: 0.5 + id / 10,
  fit_adjusted: 40 + id * 10,
  flag_count: 0,
  verification_status: "skipped",
  externally_supported: 0,
  ...extra,
});

const show = () =>
  render(
    <MemoryRouter>
      <ToastProvider>
        <ApplicationsList jobId={1} />
      </ToastProvider>
    </MemoryRouter>
  );

const codes = () =>
  within(screen.getByRole("table"))
    .getAllByRole("link")
    .map((a) => a.textContent);

afterEach(() => vi.restoreAllMocks());

describe("sorting", () => {
  it("puts the highest adjusted fit first, unscored last, and does not change the input", () => {
    const rows = [row(1, { fit_adjusted: null }), row(2), row(3, { fit_adjusted: 0 })];
    const copy = [...rows];
    expect(sortByFit(rows).map((r) => r.id)).toEqual([2, 3, 1]);
    expect(rows).toEqual(copy);
  });

  it("sorts by any column and flips on a second click", () => {
    const rows = [row(1), row(2, { stage: "shortlisted" }), row(3)];
    expect(sortApplications(rows, DEFAULT_SORT).map((r) => r.id)).toEqual([3, 2, 1]);
    expect(sortApplications(rows, { key: "code", direction: "ascending" }).map((r) => r.id)).toEqual([1, 2, 3]);
    expect(sortApplications(rows, { key: "stage", direction: "descending" }).map((r) => r.id)[0]).toBe(2);
    expect(nextSort({ key: "fit", direction: "descending" }, "fit")).toEqual({ key: "fit", direction: "ascending" });
    expect(nextSort({ key: "fit", direction: "descending" }, "code")).toEqual({ key: "code", direction: "ascending" });
  });
});

describe("ApplicationsList", () => {
  it("shows a skeleton while loading", () => {
    vi.spyOn(api, "jobApplications").mockReturnValue(new Promise(() => undefined));
    const { container } = show();
    expect(container.querySelector("[aria-hidden='true']")).toBeInTheDocument();
  });

  it("lists blind codes only, never names or emails", async () => {
    vi.spyOn(api, "jobApplications").mockResolvedValue([row(1), row(12)] as never);
    show();
    expect(await screen.findByRole("link", { name: "CV-000012" })).toHaveAttribute("href", "/app/candidates/12");
    expect(screen.queryByText(/Person \d/)).not.toBeInTheDocument();
    expect(screen.queryByText(/@example.com/)).not.toBeInTheDocument();
  });

  it("starts with the best fit first and sorts by a column header", async () => {
    vi.spyOn(api, "jobApplications").mockResolvedValue([row(1), row(2), row(3)] as never);
    const user = userEvent.setup();
    show();
    await screen.findByRole("table");
    expect(codes()).toEqual(["CV-000003", "CV-000002", "CV-000001"]);
    expect(screen.getByRole("columnheader", { name: "Fit" })).toHaveAttribute("aria-sort", "descending");
    await user.click(screen.getByRole("button", { name: "Candidate" }));
    expect(codes()).toEqual(["CV-000001", "CV-000002", "CV-000003"]);
    expect(screen.getByRole("columnheader", { name: "Candidate" })).toHaveAttribute("aria-sort", "ascending");
    await user.click(screen.getByRole("button", { name: "Candidate" }));
    expect(codes()).toEqual(["CV-000003", "CV-000002", "CV-000001"]);
  });

  it("shows the stage, fit, coverage and applied date", async () => {
    vi.spyOn(api, "jobApplications").mockResolvedValue([row(2, { stage: "shortlisted" })] as never);
    show();
    const line = (await screen.findByRole("link", { name: "CV-000002" })).closest("tr") as HTMLElement;
    expect(within(line).getByText("Shortlisted")).toBeInTheDocument();
    expect(within(line).getByText("60")).toBeInTheDocument();
    expect(within(line).getByText("70%")).toBeInTheDocument();
  });

  it("shows a rejected application in the neutral tone, not red", async () => {
    vi.spyOn(api, "jobApplications").mockResolvedValue([row(2, { stage: "rejected" })] as never);
    show();
    const line = (await screen.findByRole("link", { name: "CV-000002" })).closest("tr") as HTMLElement;
    expect(within(line).getByText("Rejected").className).toMatch(/tint-neutral/);
    expect(within(line).getByText("Rejected").className).not.toMatch(/danger/);
  });

  it("shows where a pending CV waits in the queue", async () => {
    vi.spyOn(api, "jobApplications").mockResolvedValue([
      row(1, { parse_status: "pending", assessment_status: null, fit_adjusted: null, job_status: "queued", job_kind: "parse", queue_position: 3 }),
    ] as never);
    show();
    expect(await screen.findByText("Reading the CV · Queued, position 3")).toBeInTheDocument();
  });

  it("offers a reparse for a CV that failed", async () => {
    vi.spyOn(api, "jobApplications").mockResolvedValue([row(4, { parse_status: "failed", parse_error: "No text found" })] as never);
    vi.spyOn(api, "reparse").mockResolvedValue({} as never);
    const user = userEvent.setup();
    show();
    await user.click(await screen.findByRole("button", { name: "Reparse CV for CV-000004" }));
    expect(api.reparse).toHaveBeenCalledWith(4);
  });

  it("says when there are no applications", async () => {
    vi.spyOn(api, "jobApplications").mockResolvedValue([] as never);
    show();
    expect(await screen.findByText("No applications yet")).toBeInTheDocument();
  });

  it("shows an error and loads again at once on retry", async () => {
    const spy = vi.spyOn(api, "jobApplications").mockRejectedValueOnce(new Error("Boom"));
    const user = userEvent.setup();
    show();
    expect(await screen.findByText("Boom")).toBeInTheDocument();
    spy.mockResolvedValue([] as never);
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("No applications yet")).toBeInTheDocument();
  });
});

describe("CV security", () => {
  it("marks a candidate whose CV raised a HIGH or MEDIUM security flag, and no one else", async () => {
    vi.spyOn(api, "jobApplications").mockResolvedValue([
      row(1, { parse_flags: [{ severity: "HIGH" }, { severity: "MEDIUM" }] }),
      row(2, { parse_flags: [{ severity: "LOW" }] }),
      row(3),
    ] as never);
    show();
    expect(await screen.findByRole("img", { name: "CV security flags: 2" })).toBeInTheDocument();
    expect(screen.getAllByRole("img", { name: /CV security flags/ })).toHaveLength(1);
  });
});

import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../../../api.js";
import { renderPage as render, signInAs } from "../testing";
import DataRetention from "./DataRetention";
import { previewSummary, sweepWarning } from "./retentionTypes";

const POLICY = {
  retention_days_after_close: 180,
  text: "The personal data of candidates who were not hired is removed 180 days after the job closes.",
};

function overview(extra = {}) {
  return {
    policy: POLICY,
    next_sweep: { at: "2026-11-06T09:00:00", last_run_at: "2026-11-05T09:00:00", pending: null, job_id: null },
    history: [
      {
        id: 3,
        at: "2026-11-05T09:00:00",
        actor: "Test Admin",
        actor_email: "admin@example.com",
        dry_run: false,
        applications: 2,
        files_deleted: 3,
        demographics: 1,
        job_ids: [4],
      },
      { id: 2, at: "2026-11-04T09:00:00", actor: "system", actor_email: null, dry_run: true, applications: 0, files_deleted: 0 },
    ],
    hired_to_archive: [{ application_id: 12, reference: "CV-000012", job_id: 4, job_title: "Backend engineer", job_status: "closed" }],
    ...extra,
  };
}

const PREVIEW = {
  dry_run: true,
  retention_days: 180,
  cutoff: "2026-05-09T09:00:00",
  applications: [
    {
      application_id: 7,
      reference: "CV-000007",
      job_id: 4,
      job_title: "Backend engineer",
      job_closed_at: "2026-04-01T09:00:00",
      stage: "rejected",
      cv_file: true,
      offer_letters: 0,
      personal_fields: ["name", "email", "phone"],
      demographics: true,
      notes: 1,
    },
  ],
  totals: { applications: 1, cv_files: 1, offer_letters: 0, demographics: 1, notes: 1 },
};

const renderPage = () => render(<DataRetention />, { path: "/app/retention" });
const mock = (o: unknown = overview(), p: unknown = PREVIEW) => {
  vi.spyOn(api, "retention").mockResolvedValue(o as never);
  vi.spyOn(api, "retentionPreview").mockResolvedValue(p as never);
};

beforeEach(() => signInAs("admin"));
afterEach(() => vi.restoreAllMocks());

describe("retention wording", () => {
  it("sums up the preview and warns before a sweep", () => {
    expect(previewSummary(PREVIEW.totals)).toBe("1 application: 1 CV file, 0 offer letters, 1 set of self-ID answers and 1 note.");
    expect(sweepWarning(0)).toMatch(/nothing will be removed/);
    expect(sweepWarning(2)).toMatch(/2 applications listed in the preview. This cannot be undone./);
  });
});

describe("the Data retention page", () => {
  it("shows a skeleton while loading", () => {
    vi.spyOn(api, "retention").mockReturnValue(new Promise(() => undefined));
    vi.spyOn(api, "retentionPreview").mockReturnValue(new Promise(() => undefined));
    renderPage();
    expect(screen.getByRole("status", { name: "Loading data retention" })).toBeInTheDocument();
  });

  it("shows the policy, the next sweep, the preview and the history", async () => {
    mock();
    renderPage();
    const policy = await screen.findByRole("region", { name: "Policy" });
    expect(within(policy).getByText(POLICY.text)).toBeInTheDocument();
    expect(within(policy).getByText(/180 days after a job closes/)).toBeInTheDocument();
    expect(within(policy).getByText(/Next sweep:/)).toBeInTheDocument();
    const preview = await screen.findByRole("region", { name: "Dry-run preview" });
    expect(within(preview).getByText("CV-000007")).toBeInTheDocument();
    expect(within(preview).getByText("name, email, phone")).toBeInTheDocument();
    expect(within(preview).getByText(/Nothing is changed by this preview/)).toBeInTheDocument();
    const history = screen.getByRole("region", { name: "Sweep history" });
    const rows = within(history).getAllByRole("row");
    expect(rows).toHaveLength(3);
    expect(rows[1]).toHaveTextContent("Test Admin (admin@example.com)");
    expect(rows[1]).toHaveTextContent("Sweep");
    expect(rows[2]).toHaveTextContent("Dry run");
  });

  it("says so when nothing is due and no sweep has run", async () => {
    mock(
      overview({ history: [], hired_to_archive: [], next_sweep: { at: "2026-11-05T09:00:00", last_run_at: null, pending: null } }),
      { ...PREVIEW, applications: [], totals: { applications: 0 } }
    );
    renderPage();
    expect(await screen.findByText("Nothing is due for removal.")).toBeInTheDocument();
    expect(screen.getByText("No sweep has run yet.")).toBeInTheDocument();
    expect(screen.getByText(/it has not run yet/)).toBeInTheDocument();
    expect(screen.getByText(/No hired candidate's application is waiting/)).toBeInTheDocument();
  });

  it("runs a sweep now only after a confirmation that says how many will be removed", async () => {
    mock();
    vi.spyOn(api, "runRetentionSweep").mockResolvedValue({ job_id: 5, status: "queued", dry_run: false } as never);
    const user = userEvent.setup();
    renderPage();
    await screen.findByRole("region", { name: "Dry-run preview" });
    await user.click(screen.getByRole("button", { name: "Run now" }));
    expect(api.runRetentionSweep).not.toHaveBeenCalled();
    const dialog = screen.getByRole("dialog", { name: "Run the sweep now" });
    expect(dialog).toHaveTextContent("personal data of 1 application listed in the preview");
    await user.click(within(dialog).getByRole("button", { name: "Yes, run the sweep" }));
    await waitFor(() => expect(api.runRetentionSweep).toHaveBeenCalledTimes(1));
    expect(await screen.findByText(/The sweep is queued/)).toBeInTheDocument();
    await waitFor(() => expect(api.retention).toHaveBeenCalledTimes(2));
  });

  it("goes back without running when the confirmation is cancelled", async () => {
    mock();
    vi.spyOn(api, "runRetentionSweep");
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: "Run now" }));
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Go back" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(api.runRetentionSweep).not.toHaveBeenCalled();
  });

  it("shows a queued sweep instead of the next date", async () => {
    mock(overview({ next_sweep: { at: "2026-11-05T09:00:00", last_run_at: null, pending: "queued", job_id: 5 } }));
    renderPage();
    expect(await screen.findByText(/A sweep is queued/)).toBeInTheDocument();
  });

  it("archives a hired candidate's application after a confirmation", async () => {
    mock();
    vi.spyOn(api, "archiveApplication").mockResolvedValue({ application_id: 12, anonymised: true } as never);
    const user = userEvent.setup();
    renderPage();
    const hired = await screen.findByRole("region", { name: "Hired candidates" });
    await user.click(within(hired).getByRole("button", { name: "Archive CV-000012" }));
    expect(api.archiveApplication).not.toHaveBeenCalled();
    const dialog = screen.getByRole("dialog", { name: "Archive CV-000012" });
    await user.click(within(dialog).getByRole("button", { name: "Yes, archive" }));
    await waitFor(() => expect(api.archiveApplication).toHaveBeenCalledWith(12));
    expect(await screen.findByText("CV-000012 was archived")).toBeInTheDocument();
    await waitFor(() => expect(api.retention).toHaveBeenCalledTimes(2));
  });

  it("shows a refusal with a retry that loads again at once", async () => {
    vi.spyOn(api, "retention").mockRejectedValueOnce(new Error("You do not have access to this"));
    vi.spyOn(api, "retentionPreview").mockResolvedValue(PREVIEW as never);
    const user = userEvent.setup();
    renderPage();
    expect(await screen.findByRole("alert")).toHaveTextContent("You do not have access to this");
    vi.spyOn(api, "retention").mockReturnValue(new Promise(() => undefined));
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(screen.getByRole("status", { name: "Loading data retention" })).toBeInTheDocument();
  });
});

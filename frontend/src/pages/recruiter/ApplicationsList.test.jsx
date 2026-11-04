import { render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../../api.js";
import ApplicationsList, { sortByFit } from "./ApplicationsList.jsx";

const row = (id, name, extra = {}) => ({
  id,
  candidate_name: name,
  email: `${name.toLowerCase()}@example.com`,
  created_at: `2026-01-0${id}T10:00:00`,
  stage: "applied",
  parse_status: "parsed",
  parse_error: null,
  assessment_status: "done",
  overall_fit: 3,
  coverage: 0.5,
  fit_adjusted: null,
  flag_count: 0,
  ...extra,
});

describe("sortByFit", () => {
  it("puts the highest adjusted fit first, unscored last, and does not change the input", () => {
    const rows = [
      row(1, "Low", { fit_adjusted: 20 }),
      row(2, "None", { assessment_status: null, overall_fit: null, coverage: null }),
      row(3, "High", { fit_adjusted: 85.5 }),
      row(4, "Mid", { fit_adjusted: 20 }),
    ];
    const sorted = sortByFit(rows);
    expect(sorted.map((r) => r.candidate_name)).toEqual(["High", "Mid", "Low", "None"]);
    expect(rows[0].candidate_name).toBe("Low");
  });

  it("ranks a zero score above no score", () => {
    const sorted = sortByFit([row(1, "None", { fit_adjusted: null }), row(2, "Zero", { fit_adjusted: 0 })]);
    expect(sorted.map((r) => r.candidate_name)).toEqual(["Zero", "None"]);
  });
});

describe("ApplicationsList verification column", () => {
  beforeEach(() => vi.restoreAllMocks());

  it("shows the verification status and the number of externally supported claims", async () => {
    vi.spyOn(api, "jobApplications").mockResolvedValue([
      row(1, "Alice", { fit_adjusted: 50, verification_status: "done", externally_supported: 4 }),
      row(2, "Bob", { fit_adjusted: 40, verification_status: "skipped", externally_supported: 0 }),
      row(3, "Cara", { fit_adjusted: 30, verification_status: "failed" }),
      row(4, "Dev", { fit_adjusted: 20, verification_status: "running" }),
      row(5, "Eli", { fit_adjusted: 10 }),
    ]);
    render(
      <MemoryRouter>
        <ApplicationsList jobId={1} />
      </MemoryRouter>
    );
    expect(await screen.findByRole("columnheader", { name: "Verification" })).toBeInTheDocument();
    // the Verification column comes right after CV parsing
    const cell = (index) => within(screen.getAllByRole("row")[index + 1]).getAllByRole("cell")[3];
    expect(within(cell(0)).getByText("done")).toBeInTheDocument();
    expect(within(cell(0)).getByText("4 confirmed")).toBeInTheDocument();
    expect(within(cell(1)).getByText("skipped")).toBeInTheDocument();
    expect(within(cell(1)).queryByText(/confirmed/)).not.toBeInTheDocument();
    expect(within(cell(2)).getByText("failed")).toBeInTheDocument();
    expect(within(cell(3)).getByText("running")).toBeInTheDocument();
    expect(cell(4)).toHaveTextContent("–");
  });
});

describe("ApplicationsList", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("shows the adjusted fit column and lists the best candidate first", async () => {
    vi.spyOn(api, "jobApplications").mockResolvedValue([
      row(1, "Alice", { fit_adjusted: 41.2, overall_fit: 4.1, coverage: 0.4 }),
      row(2, "Bob", { fit_adjusted: 77.5, overall_fit: 3.2, coverage: 1 }),
      row(3, "Cara", { assessment_status: null, overall_fit: null, coverage: null }),
    ]);
    render(
      <MemoryRouter>
        <ApplicationsList jobId="1" />
      </MemoryRouter>
    );
    expect(await screen.findByRole("columnheader", { name: "Fit (adjusted)" })).toBeInTheDocument();
    const rows = screen.getAllByRole("row").slice(1);
    expect(rows).toHaveLength(3);
    expect(within(rows[0]).getByText("Bob")).toBeInTheDocument();
    expect(within(rows[0]).getByText("78")).toBeInTheDocument();
    expect(within(rows[1]).getByText("Alice")).toBeInTheDocument();
    expect(within(rows[1]).getByText("41")).toBeInTheDocument();
    expect(within(rows[2]).getByText("Cara")).toBeInTheDocument();
  });
});

describe("ApplicationsList queue position", () => {
  beforeEach(() => vi.restoreAllMocks());

  it("shows where a pending CV waits in the queue", async () => {
    vi.spyOn(api, "jobApplications").mockResolvedValue([
      row(1, "Alice", {
        parse_status: "pending",
        assessment_status: null,
        job_status: "queued",
        job_kind: "parse",
        queue_position: 4,
      }),
      row(2, "Bob", {
        parse_status: "pending",
        assessment_status: null,
        job_status: "running",
        job_kind: "parse",
        queue_position: null,
      }),
      row(3, "Cara", { assessment_status: "done" }),
    ]);
    render(
      <MemoryRouter>
        <ApplicationsList jobId={1} />
      </MemoryRouter>
    );
    expect(await screen.findByText("Queued, position 4")).toBeInTheDocument();
    expect(screen.getByText("Running")).toBeInTheDocument();
    expect(screen.queryAllByText(/Queued, position/)).toHaveLength(1);
  });
});

import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import DimensionTable from "../../components/DimensionTable.jsx";
import { api } from "../../api.js";
import ApplicationPage from "./ApplicationPage.jsx";

const evidence = (claim_id, verdict, text) => ({
  id: 1,
  claim_id,
  section: "experience",
  text,
  source: "cv",
  verdict,
  confidence: 0.6,
  reason: "Because of the dates.",
  verified_by: "cv_internal",
  notes: [],
});

const dimensions = [
  {
    dimension_key: "api",
    name: "API development",
    weight: 0.5,
    must_have: true,
    level: 4,
    confidence: 0.65,
    source: "llm",
    rationales: { experience: "Built several APIs." },
    notes: [],
    must_have_gap: false,
    evidence: [evidence("exp-0", "supported", "Worked as Developer at Acme.")],
  },
  {
    dimension_key: "docker",
    name: "Docker",
    weight: 0.3,
    must_have: true,
    level: null,
    confidence: null,
    source: "llm",
    rationales: {},
    notes: [],
    must_have_gap: true,
    evidence: [],
  },
  {
    dimension_key: "sql",
    name: "SQL",
    weight: 0.2,
    must_have: false,
    level: 3,
    confidence: 0.3,
    source: "fallback",
    rationales: {},
    notes: [],
    must_have_gap: false,
    evidence: [],
  },
];

describe("DimensionTable", () => {
  it("shows null as Insufficient evidence, not as a level", () => {
    render(<DimensionTable dimensions={dimensions} />);
    expect(screen.getByText("Insufficient evidence")).toBeInTheDocument();
    expect(screen.getAllByRole("img", { name: /Level \d of 5/ })).toHaveLength(2);
    expect(screen.queryByRole("img", { name: "Level 1 of 5" })).not.toBeInTheDocument();
  });

  it("shows the must-have gap badge and the fallback badge only where they apply", () => {
    render(<DimensionTable dimensions={dimensions} />);
    expect(screen.getAllByText("Must-have gap")).toHaveLength(1);
    expect(screen.getAllByText("Fallback")).toHaveLength(1);
  });

  it("expands a row to show the rationale and cited evidence with verdicts", async () => {
    const user = userEvent.setup();
    render(<DimensionTable dimensions={dimensions} />);
    expect(screen.queryByText("Built several APIs.")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /API development/ }));
    expect(screen.getByText("Built several APIs.")).toBeInTheDocument();
    expect(screen.getByText("Worked as Developer at Acme.")).toBeInTheDocument();
    expect(screen.getByText("Supported")).toBeInTheDocument();
  });
});

const assessment = {
  status: "done",
  error: null,
  rubric_version: 2,
  started_at: "2026-01-01T00:00:00",
  overall_fit: 3.6,
  coverage: 0.8,
  fit_adjusted: 62.4,
  mode: "hybrid",
  flags: [{ type: "must_have_gap", detail: "Must-have 'Docker': insufficient evidence." }],
  notes: [],
  dimensions,
  evidence: [evidence("exp-0", "contradicted", "Worked as Developer at Acme.")],
};

function renderPage() {
  render(
    <MemoryRouter initialEntries={["/recruiter/applications/7"]}>
      <Routes>
        <Route path="/recruiter/applications/:applicationId" element={<ApplicationPage />} />
      </Routes>
    </MemoryRouter>
  );
}

describe("ApplicationPage verification", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(api, "application").mockResolvedValue({ id: 7, job_id: 1, parse_status: "parsed" });
    vi.spyOn(api, "assessment").mockResolvedValue({
      ...assessment,
      evidence: [
        {
          ...evidence("proj-0", "supported", "Built Shop."),
          verified_by: ["cv_internal", "github_repo"],
          externally_supported: true,
        },
      ],
    });
    vi.spyOn(api, "verification").mockResolvedValue({
      status: "done",
      mode: "online",
      counts: { checks: 1, supported: 1, partly_supported: 0, contradicted: 0, unverifiable: 0, externally_supported: 1 },
      claims: [],
      requests: [],
    });
  });

  it("has a Verification tab, and the evidence tab marks externally verified claims", async () => {
    const user = userEvent.setup();
    const { container } = render(
      <MemoryRouter initialEntries={["/recruiter/applications/7"]}>
        <Routes>
          <Route path="/recruiter/applications/:applicationId" element={<ApplicationPage />} />
        </Routes>
      </MemoryRouter>
    );
    await user.click(await screen.findByRole("tab", { name: "Evidence" }));
    expect(container.querySelector(".badge--verified")).toHaveTextContent(/verified/);
    expect(screen.getByText(/checked by cv_internal, github_repo/)).toBeInTheDocument();

    await user.click(screen.getByRole("tab", { name: "Verification" }));
    expect(await screen.findByTestId("verification-summary")).toHaveTextContent(/Online/);
    expect(api.verification).toHaveBeenCalledWith("7");
  });

  it("offers the Verification tab even when nothing has been scored yet", async () => {
    api.assessment.mockResolvedValue({ status: "none", flags: [], notes: [], dimensions: [], evidence: [] });
    renderPage();
    expect(await screen.findByRole("tab", { name: "Verification" })).toHaveAttribute("aria-selected", "true");
    expect(screen.queryByRole("tab", { name: "Dimensions" })).not.toBeInTheDocument();
  });
});

describe("ApplicationPage", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(api, "application").mockResolvedValue({ id: 7, job_id: 1, parse_status: "parsed" });
    vi.spyOn(api, "assessment").mockResolvedValue(assessment);
  });

  it("hides the candidate's identity until it is asked for, and records the request", async () => {
    const reveal = vi
      .spyOn(api, "revealIdentity")
      .mockResolvedValue({ name: "Jane Doe", email: "jane@example.com", phone: null });
    const user = userEvent.setup();
    renderPage();

    expect(await screen.findByRole("heading", { name: "Candidate #7" })).toBeInTheDocument();
    expect(screen.queryByText(/Jane Doe/)).not.toBeInTheDocument();
    expect(reveal).not.toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: "Show identity" }));
    expect(await screen.findByRole("heading", { name: "Jane Doe" })).toBeInTheDocument();
    expect(reveal).toHaveBeenCalledWith("7");
  });

  it("shows fit, coverage and flags, and the evidence tab groups by section", async () => {
    const user = userEvent.setup();
    renderPage();
    expect(await screen.findByText("3.6 / 5")).toBeInTheDocument();
    expect(screen.getByText("80%")).toBeInTheDocument();
    expect(screen.getByText(/1 flag for review/)).toBeInTheDocument();
    expect(screen.getByText(/never reject a candidate/)).toBeInTheDocument();

    await user.click(screen.getByRole("tab", { name: "Evidence" }));
    expect(screen.getByRole("heading", { name: "Experience" })).toBeInTheDocument();
    expect(screen.getByText("Contradicted")).toBeInTheDocument();
  });

  it("shows the adjusted fit and the scoring mode used", async () => {
    renderPage();
    expect(await screen.findByTestId("fit-adjusted")).toHaveTextContent("62 / 100");
    expect(screen.getByTestId("mode")).toHaveTextContent("Hybrid");
  });

  it("copes with an older assessment that has no adjusted fit or mode", async () => {
    api.assessment.mockResolvedValue({ ...assessment, fit_adjusted: null, mode: null });
    renderPage();
    expect(await screen.findByTestId("fit-adjusted")).toHaveTextContent("–");
    expect(screen.getByTestId("mode")).toHaveTextContent("–");
  });

  it("starts a re-assessment from the button", async () => {
    const assess = vi.spyOn(api, "assess").mockResolvedValue({ status: "pending" });
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: "Re-assess" }));
    await waitFor(() => expect(assess).toHaveBeenCalledWith("7"));
  });

  it("shows progress and elapsed time while an assessment is running", async () => {
    api.assessment.mockResolvedValue({
      ...assessment,
      status: "running",
      started_at: new Date(Date.now() - 65000).toISOString().replace("Z", ""),
    });
    renderPage();
    expect(await screen.findByText(/Assessment running/)).toBeInTheDocument();
    expect(screen.getByTestId("elapsed").textContent).toMatch(/1:0\d|1:1\d/);
    expect(screen.getByRole("button", { name: "Re-assess" })).toBeDisabled();
  });
});

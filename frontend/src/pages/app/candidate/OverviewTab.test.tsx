import { render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../../../api.js";
import { OverviewTab } from "./OverviewTab";
import type { Application, Assessment, Dimension, RankItem } from "./types";

afterEach(() => vi.restoreAllMocks());

const dimension = (extra: Partial<Dimension>): Dimension => ({
  dimension_key: "api",
  name: "API development",
  weight: 0.6,
  must_have: false,
  level: 4,
  confidence: 0.7,
  source: "llm",
  rationales: {},
  notes: [],
  must_have_gap: false,
  evidence: [],
  ...extra,
});

const result = (extra: Partial<Assessment> = {}): Assessment => ({
  status: "done",
  error: null,
  rubric_id: 1,
  rubric_version: 2,
  model: null,
  mode: "hybrid",
  started_at: null,
  finished_at: null,
  overall_fit: 3.6,
  coverage: 0.8,
  fit_adjusted: 62.4,
  flags: [],
  notes: [],
  evidence: [],
  dimensions: [dimension({}), dimension({ dimension_key: "docker", name: "Docker", weight: 0.4, level: null, must_have: true, must_have_gap: true })],
  ...extra,
});

const application = { id: 7, job_id: 1, created_at: "2026-03-02T09:00:00", stage: "screened", parse_status: "parsed" } as Application;
const rank = {
  fit_adjusted: 62.4,
  band: [50, 75],
  explanation: { top_contributors: [{ key: "api", name: "API development", level: 4, weight: 0.6 }] },
} as unknown as RankItem;

function show(props: Partial<React.ComponentProps<typeof OverviewTab>> = {}) {
  vi.spyOn(api, "verification").mockResolvedValue({
    status: "done",
    mode: "online",
    counts: { checks: 5, supported: 3, partly_supported: 1, contradicted: 0, unverifiable: 1, externally_supported: 2 },
    claims: [],
    requests: [],
  });
  return render(
    <MemoryRouter>
      <OverviewTab
        applicationId="7"
        application={application}
        result={result()}
        rankItem={rank}
        tier="possible_match"
        stage="screened"
        parsed
        {...props}
      />
    </MemoryRouter>
  );
}

describe("OverviewTab", () => {
  it("summarises the fit, its range, coverage, tier, stage and the date applied", async () => {
    show();
    const summary = screen.getByRole("region", { name: "Summary" });
    expect(within(summary).getByTestId("fit-adjusted")).toHaveTextContent("62 / 100");
    expect(within(summary).getByRole("img", { name: "Fit 62, plausible range 50 to 75" })).toBeInTheDocument();
    expect(within(summary).getByText("3.6 / 5")).toBeInTheDocument();
    expect(within(summary).getByText("80%")).toBeInTheDocument();
    expect(within(summary).getByText("Possible match")).toBeInTheDocument();
    expect(within(summary).getByText("Screened")).toBeInTheDocument();
    expect(within(summary).getByText("2 Mar 2026")).toBeInTheDocument();
    expect(within(summary).getByText("Rubric v2 · Hybrid (checklist + evidence features)")).toBeInTheDocument();
    await screen.findByTestId("verification-overview");
  });

  it("shows dashes for an older assessment without an adjusted fit or a mode", async () => {
    show({ result: result({ fit_adjusted: null, mode: null, overall_fit: null }), rankItem: undefined });
    const summary = screen.getByRole("region", { name: "Summary" });
    expect(within(summary).getByTestId("fit-adjusted")).toHaveTextContent("–");
    expect(within(summary).getByTestId("mode")).toHaveTextContent("–");
    expect(within(summary).queryByRole("img")).not.toBeInTheDocument();
    await screen.findByTestId("verification-overview");
  });

  it("lists the top contributors, a must-have gap in warning and nothing else as negative", async () => {
    show();
    const card = screen.getByRole("region", { name: "Top contributors and gaps" });
    expect(within(card).getByRole("list", { name: "Top contributors" })).toHaveTextContent("API development");
    expect(within(card).getByRole("list", { name: "Gaps" })).toHaveTextContent("Docker");
    expect(within(card).getByText("Must-have gap")).toBeInTheDocument();
    await screen.findByTestId("verification-overview");
  });

  it("calls a non-must-have dimension without a level Insufficient evidence, in neutral", async () => {
    show({
      result: result({ dimensions: [dimension({}), dimension({ dimension_key: "cloud", name: "Cloud", weight: 0.4, level: null })] }),
    });
    const badge = within(screen.getByRole("list", { name: "Gaps" })).getByText("Insufficient evidence");
    expect(badge.className).toMatch(/tint-neutral/);
    await screen.findByTestId("verification-overview");
  });

  it("shows the flags with the ownership check badge", async () => {
    show({
      result: result({
        flags: [
          { type: "must_have_gap", detail: "Must-have Docker has no evidence." },
          { type: "ownership_check", detail: "Check the repository owner." },
        ],
      }),
    });
    expect(screen.getByText("2 flags for review")).toBeInTheDocument();
    expect(screen.getByText("Check with candidate")).toBeInTheDocument();
    expect(screen.getByText(/never reject a candidate/)).toBeInTheDocument();
    await screen.findByTestId("verification-overview");
  });

  it("counts the checks and links to the Verification tab", async () => {
    show();
    expect(await screen.findByTestId("verification-overview")).toHaveTextContent("5 checks: 3 supported, 1 partly supported, 0 contradicted, 1 unverifiable. 2 confirmed by an outside source.");
    expect(screen.getByRole("link", { name: "Open verification" })).toHaveAttribute("href", "/app/candidates/7?tab=verification");
  });

  it("does not ask for verification before the CV is read", () => {
    show({ parsed: false });
    expect(api.verification).not.toHaveBeenCalled();
    expect(screen.queryByText("Evidence checks")).not.toBeInTheDocument();
  });

  it("says there is nothing to summarise without scores", () => {
    show({ result: result({ dimensions: [] }), parsed: false });
    expect(screen.getByText("There are no scores to summarise yet.")).toBeInTheDocument();
  });
});

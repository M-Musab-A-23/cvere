import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, api } from "../../../../api.js";
import { ToastProvider } from "../../../../components/ui/Toast";
import type { RankItem } from "../../candidate/types";
import { RankingTab } from "./RankingTab";
import { allowedFor, applyFilters, canCompare, disagreeingItems, groupByTier, rankDisplay, reasonProblem, NO_FILTERS } from "./rankingHelpers";

function candidate(id: number, extra: Partial<RankItem> & { name?: string | null } = {}) {
  return {
    application_id: id,
    rank: id,
    label: `CV-00000${id}`,
    name: null,
    stage: "screened",
    tier: "possible_match",
    fit_adjusted: 70 - id * 5,
    band: [50 - id, 80 - id] as [number, number],
    coverage: 1,
    tie_group: null,
    stability: { min_rank: id, max_rank: id, label: "stable" as const },
    flags: [],
    suggested: false,
    suggestion_reasons: [],
    explanation: {
      top_contributors: [{ key: "py", name: "Python", level: 5, weight: 0.4, contribution: 2 }],
      separating_dimensions: [{ key: "sql", name: "SQL", level: 2, level_above: 4 }],
      must_have_gaps: [],
      contradicted_claims: [],
      coverage: 1,
    },
    ...extra,
  };
}

const ranking = (candidates: unknown[]) => ({
  snapshot_id: 7,
  created_at: "2026-01-01T10:00:00",
  rubric_version: 2,
  mode: "hybrid",
  shortlist_target: 5,
  candidates,
});

const FIELD = [
  candidate(1, { tier: "strong_match", suggested: true }),
  candidate(2, { tie_group: 1 }),
  candidate(3, { tie_group: 1, flags: [{ type: "must_have_gap", detail: "Must-have 'SQL': level 1." }] }),
  candidate(4, {
    tier: "insufficient_evidence",
    stability: { min_rank: 2, max_rank: 7, label: "sensitive" },
    flags: [{ type: "ownership_check", claim_id: "proj-0", detail: "Check with candidate: not listed." }],
  }),
  candidate(5, { flags: [{ type: "contradicted_claim", claim_id: "exp-0", detail: "The CV contradicts itself." }] }),
];

const show = () =>
  render(
    <MemoryRouter>
      <ToastProvider>
        <RankingTab jobId={1} />
      </ToastProvider>
    </MemoryRouter>
  );
const row = (label: string) => screen.getByRole("checkbox", { name: `Select ${label}` }).closest("tr") as HTMLElement;

afterEach(() => vi.restoreAllMocks());

describe("ranking helpers", () => {
  it("shows the plain rank or the whole tie range", () => {
    expect(rankDisplay(FIELD[0], FIELD)).toEqual({ tied: false, text: "1" });
    expect(rankDisplay(FIELD[2], FIELD)).toEqual({ tied: true, text: "[2–3]" });
  });

  it("keeps the ranking order and combines filters", () => {
    expect(applyFilters(FIELD, { ...NO_FILTERS, mustHaveGap: true }).map((i) => i.application_id)).toEqual([3]);
    expect(applyFilters(FIELD, { ...NO_FILTERS, tier: "possible_match" }).map((i) => i.application_id)).toEqual([2, 3, 5]);
  });

  it("groups by tier in tier order and leaves out empty tiers", () => {
    const groups = groupByTier(FIELD);
    expect(groups.map((g) => g.tier)).toEqual(["strong_match", "possible_match", "insufficient_evidence"]);
    expect(groups[1].items.map((i) => i.application_id)).toEqual([2, 3, 5]);
  });

  it("flags shortlisting the not-suggested and rejecting the suggested, and always undoing a rejection", () => {
    expect(disagreeingItems(FIELD.slice(0, 2), "shortlist").map((i) => i.application_id)).toEqual([2]);
    expect(disagreeingItems(FIELD.slice(0, 2), "reject").map((i) => i.application_id)).toEqual([1]);
    expect(disagreeingItems(FIELD.slice(0, 2), "undo_reject")).toHaveLength(2);
    expect(disagreeingItems(FIELD.slice(0, 2), "undo")).toHaveLength(0);
  });

  it("needs two to four for a comparison, the right stage for a decision and ten characters of reason", () => {
    expect([1, 2, 4, 5].map(canCompare)).toEqual([false, true, true, false]);
    expect(allowedFor(FIELD.slice(0, 2), "shortlist")).toBe(true);
    expect(allowedFor(FIELD.slice(0, 2), "undo")).toBe(false);
    expect(allowedFor([], "shortlist")).toBe(false);
    expect(reasonProblem("  short  ")).toMatch(/at least 10/);
    expect(reasonProblem("Long enough reason")).toBeNull();
  });
});

describe("RankingTab", () => {
  beforeEach(() => {
    vi.spyOn(api, "ranking").mockResolvedValue(ranking(FIELD) as never);
  });

  it("groups the candidates by tier, each group labelled with its count", async () => {
    show();
    const table = await screen.findByRole("table", { name: "Ranking" });
    const groups = within(table).getAllByRole("rowgroup").slice(1);
    expect(groups.map((g) => g.getAttribute("data-tier"))).toEqual(["strong_match", "possible_match", "insufficient_evidence"]);
    expect(within(groups[1]).getAllByRole("checkbox")).toHaveLength(3);
  });

  it("draws the uncertainty band for each candidate", async () => {
    show();
    await screen.findByRole("table", { name: "Ranking" });
    expect(within(row("CV-000001")).getByRole("img", { name: "Fit 65, plausible range 49 to 79" })).toBeInTheDocument();
  });

  it("is blinded by default and shows names only after the recruiter asks", async () => {
    const spy = vi.spyOn(api, "ranking").mockResolvedValue(ranking(FIELD) as never);
    const user = userEvent.setup();
    show();
    await screen.findByRole("table", { name: "Ranking" });
    expect(spy).toHaveBeenLastCalledWith(1, false);
    spy.mockResolvedValue(ranking(FIELD.map((c) => ({ ...c, name: `Person ${c.application_id}` }))) as never);
    await user.click(screen.getByRole("switch", { name: "Show candidate names" }));
    await waitFor(() => expect(spy).toHaveBeenLastCalledWith(1, true));
    expect(await screen.findByRole("link", { name: "Person 1" })).toBeInTheDocument();
  });

  it("shows tier, suggestion, stability and flags, with unverifiable evidence never red", async () => {
    show();
    await screen.findByRole("table", { name: "Ranking" });
    expect(within(row("CV-000001")).getByText("Suggested")).toBeInTheDocument();
    expect(within(row("CV-000004")).getByText("Sensitive")).toBeInTheDocument();
    expect(within(row("CV-000001")).getByText("Stable")).toBeInTheDocument();
    expect(within(row("CV-000004")).getByText("Check with candidate")).toBeInTheDocument();
    expect(within(row("CV-000005")).getByText("Contradicted")).toBeInTheDocument();
    expect(within(row("CV-000004")).getAllByText("Insufficient evidence")[0].className).toMatch(/tint-neutral/);
  });

  it("labels every stage from the shared map, hired included, and offers labelled stage filters", async () => {
    vi.spyOn(api, "ranking").mockResolvedValue(ranking([candidate(1, { stage: "hired" }), candidate(2, { stage: "interview_scheduled" })]) as never);
    show();
    await screen.findByRole("table", { name: "Ranking" });
    expect(within(row("CV-000001")).getByText("Hired")).toBeInTheDocument();
    expect(within(row("CV-000002")).getByText("Interview scheduled")).toBeInTheDocument();
    expect(screen.queryByText("hired")).not.toBeInTheDocument();
    expect(screen.queryByText("interview_scheduled")).not.toBeInTheDocument();
    const stages = within(screen.getByRole("combobox", { name: "Stage" })).getAllByRole("option").map((o) => o.textContent);
    expect(stages).toEqual(["All stages", "Screened", "Shortlisted", "Interview scheduled", "Interviewed", "Rejected"]);
  });

  it("shows a rejected candidate in the neutral tone and keeps red for a contradicted claim", async () => {
    vi.spyOn(api, "ranking").mockResolvedValue(
      ranking([candidate(1, { stage: "rejected", flags: [{ type: "contradicted_claim", claim_id: "exp-0", detail: "The CV contradicts itself." }] })]) as never
    );
    show();
    await screen.findByRole("table", { name: "Ranking" });
    expect(within(row("CV-000001")).getByText("Rejected").className).toMatch(/tint-neutral/);
    expect(within(row("CV-000001")).getByText("Contradicted").className).toMatch(/tint-danger/);
  });

  it("renders candidates in a tie group as tied with their rank range", async () => {
    show();
    await screen.findByRole("table", { name: "Ranking" });
    expect(within(row("CV-000002")).getByText("[2–3]")).toBeInTheDocument();
  });

  it("expands a row to show contributors and separating dimensions", async () => {
    const user = userEvent.setup();
    show();
    await user.click(await screen.findByRole("button", { name: "Why CV-000002 is ranked here" }));
    expect(screen.getByText("What separates them from rank 1")).toBeInTheDocument();
    expect(screen.getByText(/SQL: level 2 here, 4 above/)).toBeInTheDocument();
  });

  it("explains that no ranking exists yet", async () => {
    vi.spyOn(api, "ranking").mockRejectedValue(new ApiError("Not found", 404));
    show();
    expect(await screen.findByText("No ranking yet")).toBeInTheDocument();
  });

  it("asks for no reason when shortlisting a suggested candidate", async () => {
    vi.spyOn(api, "bulkDecision").mockResolvedValue({} as never);
    const user = userEvent.setup();
    show();
    await user.click(await screen.findByRole("checkbox", { name: "Select CV-000001" }));
    await user.click(screen.getByRole("button", { name: "Shortlist" }));
    const dialog = screen.getByRole("dialog", { name: "Shortlist 1 candidate" });
    expect(within(dialog).queryByLabelText("Reason")).not.toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Confirm" }));
    await waitFor(() => expect(api.bulkDecision).toHaveBeenCalledWith(1, [1], "shortlist", undefined));
    expect(await screen.findByText("1 candidate shortlisted")).toBeInTheDocument();
  });

  it("will not send a short reason against the suggestion, then sends it with the reason", async () => {
    vi.spyOn(api, "bulkDecision").mockResolvedValue({} as never);
    const user = userEvent.setup();
    show();
    await user.click(await screen.findByRole("checkbox", { name: "Select CV-000002" }));
    await user.click(screen.getByRole("button", { name: "Shortlist" }));
    const dialog = screen.getByRole("dialog", { name: "Shortlist 1 candidate" });
    expect(within(dialog).getByText(/The system did not suggest CV-000002/)).toBeInTheDocument();
    await user.type(within(dialog).getByLabelText("Reason"), "short");
    await user.click(within(dialog).getByRole("button", { name: "Confirm" }));
    expect(api.bulkDecision).not.toHaveBeenCalled();
    expect(within(dialog).getByText(/Write at least 10 characters/)).toBeInTheDocument();
    await user.type(within(dialog).getByLabelText("Reason"), " but the project is strong");
    await user.click(within(dialog).getByRole("button", { name: "Confirm" }));
    await waitFor(() => expect(api.bulkDecision).toHaveBeenCalledWith(1, [2], "shortlist", "short but the project is strong"));
  });

  it("shows the server's message when a decision is refused", async () => {
    vi.spyOn(api, "bulkDecision").mockRejectedValue(new Error("Stage changed"));
    const user = userEvent.setup();
    show();
    await user.click(await screen.findByRole("checkbox", { name: "Select CV-000001" }));
    await user.click(screen.getByRole("button", { name: "Shortlist" }));
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Confirm" }));
    expect(await within(screen.getByRole("dialog")).findByRole("alert")).toHaveTextContent("Stage changed");
  });

  it("compares two candidates side by side with the differences marked", async () => {
    vi.spyOn(api, "compare").mockResolvedValue({
      candidates: [1, 2].map((id) => ({ ...candidate(id) })),
      dimensions: [
        {
          dimension_key: "py",
          name: "Python",
          weight: 0.4,
          must_have: true,
          differs: true,
          highest: [1],
          values: [
            { application_id: 1, level: 5, confidence: 0.8, evidence_count: 3 },
            { application_id: 2, level: 2, confidence: 0.4, evidence_count: 1 },
          ],
        },
      ],
    } as never);
    const user = userEvent.setup();
    show();
    const compare = await screen.findByRole("button", { name: "Compare" });
    expect(compare).toBeDisabled();
    await user.click(screen.getByRole("checkbox", { name: "Select CV-000001" }));
    expect(compare).toBeDisabled();
    await user.click(screen.getByRole("checkbox", { name: "Select CV-000002" }));
    await user.click(compare);
    const panel = await screen.findByRole("region", { name: "Compare candidates" });
    expect(api.compare).toHaveBeenCalledWith(1, [1, 2], false);
    expect(await within(panel).findByText("differs")).toBeInTheDocument();
    expect(within(panel).getByText("(highest)")).toBeInTheDocument();
    expect(within(panel).getByRole("link", { name: "CV-000002" })).toHaveAttribute("href", "/app/candidates/2");
  });
});

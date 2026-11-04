import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, api } from "../../../api.js";
import RankingTab from "./RankingTab.jsx";

function candidate(id, extra = {}) {
  return {
    application_id: id,
    rank: id,
    label: `CV-00000${id}`,
    name: null,
    stage: "screened",
    tier: "possible_match",
    fit_adjusted: 70 - id * 5,
    band: [50 - id, 80 - id],
    coverage: 1,
    tie_group: null,
    stability: { min_rank: id, max_rank: id, label: "stable" },
    flags: [],
    suggested: false,
    suggestion_reasons: [],
    explanation: {
      top_contributors: [{ key: "py", name: "Python", level: 5, weight: 0.4, contribution: 2 }],
      separating_dimensions: [{ key: "sql", name: "SQL", level: 2, level_above: 4, weighted_difference: -0.6 }],
      must_have_gaps: [],
      contradicted_claims: [],
      coverage: 1,
    },
    ...extra,
  };
}

function ranking(candidates) {
  return {
    snapshot_id: 7,
    created_at: "2026-01-01T10:00:00",
    rubric_version: 2,
    mode: "hybrid",
    shortlist_target: 5,
    candidates,
  };
}

const FIELD = [
  candidate(1, { tier: "strong_match", suggested: true }),
  candidate(2, { tie_group: 1 }),
  candidate(3, { tie_group: 1, flags: [{ type: "must_have_gap", detail: "Must-have 'SQL': level 1." }] }),
  candidate(4, {
    stability: { min_rank: 2, max_rank: 7, label: "sensitive" },
    flags: [{ type: "ownership_check", claim_id: "proj-0", detail: "Check with candidate: not listed." }],
  }),
  candidate(5, { flags: [{ type: "contradicted_claim", claim_id: "exp-0", detail: "The CV contradicts itself." }] }),
];

function renderTab() {
  return render(
    <MemoryRouter>
      <RankingTab jobId="1" />
    </MemoryRouter>
  );
}

const row = (label) => screen.getByRole("checkbox", { name: `Select ${label}` }).closest("tr");

describe("RankingTab", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(api, "ranking").mockResolvedValue(ranking(FIELD));
  });

  it("is blinded by default and shows names only after the recruiter asks", async () => {
    const user = userEvent.setup();
    api.ranking.mockImplementation(async (_job, reveal) =>
      ranking(FIELD.map((c) => ({ ...c, name: reveal ? `Person ${c.application_id}` : null })))
    );
    renderTab();
    expect(await screen.findByText("CV-000001")).toBeInTheDocument();
    expect(screen.queryByText(/Person 1/)).not.toBeInTheDocument();
    expect(api.ranking).toHaveBeenLastCalledWith("1", false);

    await user.click(screen.getByLabelText("Show candidate names"));
    expect(await screen.findByText("Person 1")).toBeInTheDocument();
    expect(api.ranking).toHaveBeenLastCalledWith("1", true);
  });

  it("shows the help line and no way to sort by raw score", async () => {
    renderTab();
    await screen.findByText("CV-000001");
    expect(
      screen.getByText("Tiers reflect evidence and uncertainty. Candidates marked tied are not meaningfully different.")
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /sort/i })).not.toBeInTheDocument();
    const order = screen.getAllByRole("checkbox", { name: /^Select / }).map((c) => c.getAttribute("aria-label"));
    expect(order).toEqual(FIELD.map((c) => `Select ${c.label}`));
  });

  it("renders candidates in a tie group as tied with their rank range", async () => {
    renderTab();
    await screen.findByText("CV-000001");
    for (const label of ["CV-000002", "CV-000003"]) {
      const cells = within(row(label));
      expect(cells.getByText("tied")).toBeInTheDocument();
      expect(cells.getByText("[2–3]")).toBeInTheDocument();
    }
    expect(within(row("CV-000001")).queryByText("tied")).not.toBeInTheDocument();
    expect(within(row("CV-000004")).getByText("4")).toBeInTheDocument();
  });

  it("shows tier, suggested marker, stability and flags", async () => {
    renderTab();
    await screen.findByText("CV-000001");
    expect(within(row("CV-000001")).getByText("Strong match")).toBeInTheDocument();
    expect(within(row("CV-000001")).getByText("Suggested")).toBeInTheDocument();
    expect(within(row("CV-000004")).getByText("sensitive")).toBeInTheDocument();
    expect(within(row("CV-000003")).getByText("Must-have gap")).toBeInTheDocument();
    expect(within(row("CV-000005")).getByText("Contradicted")).toBeInTheDocument();
    expect(within(row("CV-000004")).getByText("Check with candidate")).toBeInTheDocument();
    expect(within(row("CV-000004")).queryByText("Contradicted")).not.toBeInTheDocument();
    expect(within(row("CV-000001")).getByRole("img", { name: /plausible range/ })).toBeInTheDocument();
  });

  it("filters by tier, flag and stage without reordering", async () => {
    const user = userEvent.setup();
    renderTab();
    await screen.findByText("CV-000001");
    await user.click(screen.getByLabelText("Has must-have gap"));
    expect(screen.getAllByRole("checkbox", { name: /^Select / })).toHaveLength(1);
    await user.click(screen.getByLabelText("Has must-have gap"));
    await user.click(screen.getByLabelText("Has contradicted claim"));
    expect(screen.getByRole("checkbox", { name: "Select CV-000005" })).toBeInTheDocument();
    expect(screen.getAllByRole("checkbox", { name: /^Select / })).toHaveLength(1);
    await user.click(screen.getByLabelText("Has contradicted claim"));
    await user.selectOptions(screen.getByLabelText("Tier"), "strong_match");
    expect(screen.getAllByRole("checkbox", { name: /^Select / })).toHaveLength(1);
  });

  it("expands a row to show contributors, separating dimensions and flags", async () => {
    const user = userEvent.setup();
    renderTab();
    await screen.findByText("CV-000001");
    await user.click(screen.getByRole("button", { name: "Show explanation for CV-000003" }));
    expect(screen.getByText("Top contributors")).toBeInTheDocument();
    expect(screen.getByText(/What separates them from rank 2/)).toBeInTheDocument();
    expect(screen.getByText(/SQL: level 2 here, 4 above/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Hide explanation for CV-000003" }));
    expect(screen.queryByText("Top contributors")).not.toBeInTheDocument();
  });

  it("explains that no ranking exists yet", async () => {
    api.ranking.mockRejectedValue(new ApiError("This job has no ranking yet", 404));
    renderTab();
    expect(await screen.findByText("No ranking yet")).toBeInTheDocument();
  });

  describe("decisions", () => {
    async function selectAndOpen(user, labels, button) {
      await screen.findByText("CV-000001");
      for (const label of labels) await user.click(screen.getByRole("checkbox", { name: `Select ${label}` }));
      await user.click(screen.getByRole("button", { name: button }));
      return screen.getByRole("dialog");
    }

    it("asks for no reason when shortlisting a suggested candidate", async () => {
      const user = userEvent.setup();
      renderTab();
      const dialog = await selectAndOpen(user, ["CV-000001"], "Shortlist");
      expect(within(dialog).queryByLabelText(/Decided by/)).not.toBeInTheDocument();
      expect(within(dialog).queryByLabelText(/Reason/)).not.toBeInTheDocument();
    });

    it("asks for a reason when shortlisting someone who was not suggested", async () => {
      const user = userEvent.setup();
      renderTab();
      const dialog = await selectAndOpen(user, ["CV-000001", "CV-000002"], "Shortlist");
      expect(within(dialog).getByLabelText(/Reason/)).toBeInTheDocument();
      expect(within(dialog).getByText(/did not suggest CV-000002/)).toBeInTheDocument();
    });

    it("asks for a reason when rejecting a suggested candidate, but not otherwise", async () => {
      const user = userEvent.setup();
      renderTab();
      let dialog = await selectAndOpen(user, ["CV-000001"], "Reject");
      expect(within(dialog).getByLabelText(/Reason/)).toBeInTheDocument();
      await user.click(within(dialog).getByRole("button", { name: "Cancel" }));
      await user.click(screen.getByRole("checkbox", { name: "Select CV-000001" }));
      dialog = await selectAndOpen(user, ["CV-000004"], "Reject");
      expect(within(dialog).queryByLabelText(/Reason/)).not.toBeInTheDocument();
    });

    it("will not send a short reason, then sends the decision with the reason and no name", async () => {
      const user = userEvent.setup();
      vi.spyOn(api, "bulkDecision").mockResolvedValue({ decided: [] });
      renderTab();
      const dialog = await selectAndOpen(user, ["CV-000002"], "Shortlist");
      await user.type(within(dialog).getByLabelText(/Reason/), "short");
      await user.click(within(dialog).getByRole("button", { name: "Confirm" }));
      expect(api.bulkDecision).not.toHaveBeenCalled();
      expect(within(dialog).getByText(/at least 10 characters/)).toBeInTheDocument();

      await user.type(within(dialog).getByLabelText(/Reason/), " but now a proper reason");
      await user.click(within(dialog).getByRole("button", { name: "Confirm" }));
      await waitFor(() => expect(api.bulkDecision).toHaveBeenCalledTimes(1));
      expect(api.bulkDecision).toHaveBeenCalledWith("1", [2], "shortlist", "short but now a proper reason");
      expect(await screen.findByText(/Recorded: shortlist for 1 candidate/)).toBeInTheDocument();
    });

    it("shows the server's message when a decision is refused", async () => {
      const user = userEvent.setup();
      vi.spyOn(api, "bulkDecision").mockRejectedValue(new ApiError("Application 4 is 'rejected'", 409));
      renderTab();
      const dialog = await selectAndOpen(user, ["CV-000004"], "Reject");
      await user.click(within(dialog).getByRole("button", { name: "Confirm" }));
      expect(await within(dialog).findByText("Application 4 is 'rejected'")).toBeInTheDocument();
    });

    it("only offers a decision the selected stages allow", async () => {
      const user = userEvent.setup();
      api.ranking.mockResolvedValue(ranking([candidate(1, { stage: "shortlisted" }), candidate(2)]));
      renderTab();
      await screen.findByText("CV-000001");
      await user.click(screen.getByRole("checkbox", { name: "Select CV-000001" }));
      expect(screen.getByRole("button", { name: "Undo shortlist" })).toBeEnabled();
      expect(screen.getByRole("button", { name: "Shortlist" })).toBeDisabled();
      await user.click(screen.getByRole("checkbox", { name: "Select CV-000002" }));
      expect(screen.getByRole("button", { name: "Undo shortlist" })).toBeDisabled();
    });
  });

  describe("compare", () => {
    const comparison = {
      candidates: [1, 2].map((id) => ({ ...candidate(id), application_id: id, tier: "possible_match" })),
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
        {
          dimension_key: "sql",
          name: "SQL",
          weight: 0.3,
          must_have: false,
          differs: false,
          highest: [1, 2],
          values: [
            { application_id: 1, level: 3, confidence: 0.8, evidence_count: 2 },
            { application_id: 2, level: null, confidence: null, evidence_count: 0 },
          ],
        },
      ],
    };

    it("needs between two and four selections", async () => {
      const user = userEvent.setup();
      renderTab();
      await screen.findByText("CV-000001");
      const compare = screen.getByRole("button", { name: "Compare" });
      expect(compare).toBeDisabled();
      await user.click(screen.getByRole("checkbox", { name: "Select CV-000001" }));
      expect(compare).toBeDisabled();
      expect(screen.getByText(/select 2 to 4 to compare/)).toBeInTheDocument();
      await user.click(screen.getByRole("checkbox", { name: "Select CV-000002" }));
      expect(compare).toBeEnabled();
      await user.click(screen.getByRole("checkbox", { name: "Select CV-000003" }));
      await user.click(screen.getByRole("checkbox", { name: "Select CV-000004" }));
      expect(compare).toBeEnabled();
      await user.click(screen.getByRole("checkbox", { name: "Select CV-000005" }));
      expect(compare).toBeDisabled();
    });

    it("opens a side-by-side view with differences marked and links to each application", async () => {
      const user = userEvent.setup();
      vi.spyOn(api, "compare").mockResolvedValue(comparison);
      renderTab();
      await screen.findByText("CV-000001");
      await user.click(screen.getByRole("checkbox", { name: "Select CV-000001" }));
      await user.click(screen.getByRole("checkbox", { name: "Select CV-000002" }));
      await user.click(screen.getByRole("button", { name: "Compare" }));

      expect(await screen.findByText("Compare candidates")).toBeInTheDocument();
      expect(api.compare).toHaveBeenCalledWith("1", [1, 2], false);
      const panel = within(screen.getByRole("region", { name: "Compare candidates" }));
      expect(panel.getByText("Level 5")).toBeInTheDocument();
      expect(panel.getByText("No evidence")).toBeInTheDocument();
      const python = panel.getByText("Python").closest("tr");
      expect(python).toHaveClass("differs");
      expect(panel.getByText("SQL").closest("tr")).not.toHaveClass("differs");
      expect(panel.getByRole("link", { name: "CV-000001" })).toHaveAttribute("href", "/recruiter/applications/1");
      expect(panel.getByRole("link", { name: "CV-000002" })).toHaveAttribute("href", "/recruiter/applications/2");
    });
  });
  it("lists gap candidates in a separate group below the suggestions, with the gap named", async () => {
    api.ranking.mockResolvedValue(
      ranking([
        candidate(1, { tier: "strong_match", suggested: true }),
        candidate(2, { consider_with_gaps: true, gaps: ["SQL"], flags: [{ type: "must_have_gap", detail: "gap" }] }),
      ])
    );
    renderTab();
    const group = await screen.findByRole("region", { name: "Consider, with gaps" });
    expect(within(group).getByRole("link", { name: "CV-000002" })).toBeInTheDocument();
    expect(within(group).getByText("Must-have gap: SQL")).toBeInTheDocument();
    expect(within(group).queryByText("CV-000001")).not.toBeInTheDocument();
  });

  it("shows no gap group when nobody is in it", async () => {
    renderTab();
    await screen.findByText("CV-000001");
    expect(screen.queryByRole("region", { name: "Consider, with gaps" })).not.toBeInTheDocument();
  });
});

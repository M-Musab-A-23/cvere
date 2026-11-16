import { render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../../../api.js";
import { AssessmentTab } from "./AssessmentTab";
import { checkedItems, hasUnverifiable } from "./checkedItems";
import type { Assessment, Dimension, RankItem, VerificationData } from "./types";

afterEach(() => vi.restoreAllMocks());

const dim = (key: string, name: string, level: number | null, weight: number): Dimension => ({
  dimension_key: key,
  name,
  weight,
  must_have: false,
  level,
  confidence: null,
  source: "llm",
  rationales: {},
  notes: [],
  must_have_gap: false,
  evidence: [],
});

const result = {
  status: "done",
  rubric_version: 1,
  mode: "hybrid",
  overall_fit: 3.7,
  coverage: 0.9,
  fit_adjusted: 74.2,
  flags: [],
  notes: [],
  evidence: [],
  dimensions: [dim("py", "Python proficiency", 4, 0.22), dim("cloud", "Cloud platforms", null, 0.1)],
} as unknown as Assessment;

const rank = (extra: Partial<RankItem> = {}) =>
  ({
    application_id: 7,
    rank: 2,
    tier: "strong_match",
    fit_adjusted: 74.2,
    coverage: 0.9,
    band: [70, 88],
    tie_group: null,
    suggested: true,
    suggestion_reasons: ["Strong match with no must-have gaps."],
    flags: [],
    stability: { min_rank: 1, max_rank: 2, label: "stable" },
    explanation: {
      top_contributors: [{ key: "py", name: "Python proficiency", level: 4, weight: 0.22 }],
      separating_dimensions: [{ key: "py", name: "Python proficiency", level: 4, level_above: 5 }],
      must_have_gaps: [],
      contradicted_claims: [],
      ownership_checks: [],
      coverage: 0.9,
    },
    ...extra,
  }) as RankItem;

const verification = (claims: VerificationData["claims"], counts: VerificationData["counts"] = {}): VerificationData => ({
  status: "done",
  mode: "online",
  started_at: null,
  finished_at: null,
  error: null,
  counts,
  claims,
  requests: [],
});

const claim = (id: string, verdict: string | null, results: Array<Record<string, unknown>>) =>
  ({ claim_id: id, kind: "link", section: "projects", text: `Claim ${id}`, verdict, results }) as VerificationData["claims"][number];

const github = { verifier: "github_repo", verdict: "supported", reason: "Owner, 214 commits", evidence: [{ url: "https://github.com/aisha-r/api" }] };
const cert = { verifier: "certificate", verdict: "unverifiable", reason: "Page not reachable", evidence: [{ url: "https://credly.com/badges/x" }] };
const doi = { verifier: "publication", verdict: "partly_supported", reason: "Title matches", evidence: [{ url: "https://api.crossref.org/works/10.1" }] };
const bad = { verifier: "date_consistency", verdict: "contradicted", reason: "Dates overlap", evidence: [] };

function show(data: VerificationData | null, props: Partial<React.ComponentProps<typeof AssessmentTab>> = {}) {
  vi.spyOn(api, "verification").mockResolvedValue(data);
  return render(
    <MemoryRouter>
      <AssessmentTab applicationId="7" result={result} rankItem={rank()} ranking={[rank({ rank: 1 }), rank()]} parsed {...props} />
    </MemoryRouter>
  );
}

describe("checkedItems", () => {
  it("makes one item per checked claim, with its source, detail and verdict", () => {
    const items = checkedItems(verification([claim("a", "supported", [github]), claim("b", null, []), claim("c", null, [cert])]));
    expect(items.map((i) => i.claimId)).toEqual(["a", "c"]);
    expect(items[0]).toMatchObject({ source: "github.com/aisha-r/api", href: "https://github.com/aisha-r/api", detail: "GitHub repository: Owner, 214 commits", verdict: "supported" });
    expect(items[1].verdict).toBe("unverifiable");
  });

  it("uses the claim text when the check named no page", () => {
    expect(checkedItems(verification([claim("d", "contradicted", [bad])]))[0]).toMatchObject({ source: "Claim d", href: undefined });
  });

  it("does not link anything that is not a web address", () => {
    const odd = { ...github, evidence: [{ url: "javascript:alert(1)" }] };
    expect(checkedItems(verification([claim("e", "supported", [odd])]))[0].href).toBeUndefined();
  });
});

describe("hasUnverifiable", () => {
  it("is true from the counts, from a claim verdict or from a check", () => {
    expect(hasUnverifiable(verification([], { unverifiable: 1 }))).toBe(true);
    expect(hasUnverifiable(verification([claim("c", "unverifiable", [])]))).toBe(true);
    expect(hasUnverifiable(verification([claim("c", "supported", [cert])]))).toBe(true);
  });
  it("is false otherwise", () => {
    expect(hasUnverifiable(verification([claim("a", "supported", [github])], { unverifiable: 0 }))).toBe(false);
    expect(hasUnverifiable(null)).toBe(false);
  });
});

describe("AssessmentTab", () => {
  it("shows the rubric scores with the fit, the coverage and the rubric line", async () => {
    show(verification([]));
    const card = screen.getByRole("region", { name: "Rubric scores" });
    expect(within(card).getByTestId("rubric-fit")).toHaveTextContent("74");
    expect(within(card).getByText("fit · coverage 90%")).toBeInTheDocument();
    expect(within(card).getByText(/Rubric v1 · Hybrid .* · every level cites its claims/)).toBeInTheDocument();
    expect(within(card).getByRole("list", { name: "Dimensions" }).children).toHaveLength(2);
    expect(within(card).getByText("Insufficient evidence")).toBeInTheDocument();
    await waitFor(() => expect(api.verification).toHaveBeenCalled());
  });

  it("explains the rank with the band, the stability and the explanation lines", async () => {
    show(verification([]));
    const card = screen.getByRole("region", { name: "Why ranked here" });
    expect(within(card).getByText("Rank 2 of 2")).toBeInTheDocument();
    expect(within(card).getByRole("img", { name: "Fit 74, plausible range 70 to 88" })).toBeInTheDocument();
    expect(within(card).getByTestId("why-score")).toHaveTextContent("Score 74, likely between 70 and 88.");
    expect(within(card).getByTestId("why-score")).toHaveTextContent("between 1 and 2");
    expect(within(card).getByText("Stable")).toBeInTheDocument();
    expect(within(card).getByText("Python proficiency: level 4 (weight 22%)")).toBeInTheDocument();
    expect(within(card).getByText("Python proficiency: level 4 here, 5 above")).toBeInTheDocument();
    expect(within(card).getByText("Coverage 90% of rubric weight")).toBeInTheDocument();
    await waitFor(() => expect(api.verification).toHaveBeenCalled());
  });

  it("shows a tie as a range of ranks", async () => {
    const tied = [rank({ rank: 1, tie_group: 3 }), rank({ rank: 2, tie_group: 3 })];
    show(verification([]), { rankItem: tied[1], ranking: tied });
    expect(within(screen.getByRole("region", { name: "Why ranked here" })).getByText("Tied [1–2] of 2")).toBeInTheDocument();
    await waitFor(() => expect(api.verification).toHaveBeenCalled());
  });

  it("leaves out the ranking card for someone who has no ranking", async () => {
    show(verification([]), { rankItem: undefined, ranking: [] });
    expect(screen.queryByRole("region", { name: "Why ranked here" })).not.toBeInTheDocument();
    await waitFor(() => expect(api.verification).toHaveBeenCalled());
  });

  it("lists the checked claims with their status: supported, partly supported, unverifiable in neutral, contradicted in danger", async () => {
    show(
      verification([claim("a", "supported", [github]), claim("b", "partly_supported", [doi]), claim("c", "unverifiable", [cert]), claim("d", "contradicted", [bad])], {
        unverifiable: 1,
      })
    );
    const list = await screen.findByRole("list", { name: "Checked claims" });
    const rows = within(list).getAllByRole("listitem");
    expect(rows).toHaveLength(4);
    const badge = (row: HTMLElement, text: string) => within(row).getByText(text);
    expect(badge(rows[0], "Supported").className).toMatch(/tint-success/);
    expect(badge(rows[1], "Partly supported").className).toMatch(/tint-info/);
    expect(badge(rows[2], "Unverifiable").className).toMatch(/tint-neutral/);
    expect(badge(rows[2], "Unverifiable").className).not.toMatch(/danger|warning/);
    expect(badge(rows[3], "Contradicted").className).toMatch(/tint-danger/);
    expect(within(rows[0]).getByRole("link", { name: /github.com\/aisha-r\/api/ })).toHaveAttribute("href", "https://github.com/aisha-r/api");
    expect(screen.getByRole("link", { name: "Open verification" })).toHaveAttribute("href", "/app/candidates/7?tab=verification");
  });

  it("shows the Unverifiable is not negative callout only when something is unverifiable", async () => {
    show(verification([claim("c", "unverifiable", [cert])], { unverifiable: 1 }));
    expect(await screen.findByText("Unverifiable is not negative")).toBeInTheDocument();
  });

  it("has no callout when every check came back", async () => {
    show(verification([claim("a", "supported", [github])], { supported: 1, unverifiable: 0 }));
    await screen.findByRole("list", { name: "Checked claims" });
    expect(screen.queryByText("Unverifiable is not negative")).not.toBeInTheDocument();
  });

  it("limits the list and links to the rest", async () => {
    show(verification(["a", "b", "c", "d", "e"].map((id) => claim(id, "supported", [github]))));
    const list = await screen.findByRole("list", { name: "Checked claims" });
    expect(within(list).getAllByRole("listitem")).toHaveLength(4);
    expect(screen.getByRole("link", { name: "View all 5 checks" })).toBeInTheDocument();
  });

  it("says when claims have not been verified, or verification is off", async () => {
    const { unmount } = show({ ...verification([]), status: "none" });
    expect(await screen.findByText("Claims have not been verified yet.")).toBeInTheDocument();
    unmount();
    show({ ...verification([]), status: "skipped" });
    expect(await screen.findByText(/Verification is switched off/)).toBeInTheDocument();
  });

  it("asks nothing before the CV is read", () => {
    show(null, { parsed: false });
    expect(api.verification).not.toHaveBeenCalled();
    expect(screen.getByText("The CV has not been read yet.")).toBeInTheDocument();
  });

  it("says there are no scores when the assessment has none", () => {
    show(null, { result: { ...result, dimensions: [] }, parsed: false });
    expect(screen.getByText("There are no scores yet.")).toBeInTheDocument();
  });
});

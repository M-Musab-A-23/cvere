import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { DimensionRow, dimensionMeta } from "./DimensionRow";
import { LevelPips, hasLevel } from "./LevelPips";
import type { Dimension, Evidence } from "./types";

const evidence = (claim_id: string, extra: Partial<Evidence> = {}): Evidence => ({
  id: 1,
  claim_id,
  section: "experience",
  text: "Worked as Developer at Acme.",
  source: "cv",
  verdict: "supported",
  confidence: 0.6,
  reason: "Dates agree.",
  verified_by: ["cv_internal", "github_repo"],
  externally_supported: false,
  notes: [],
  ...extra,
});

const dimension = (extra: Partial<Dimension> = {}): Dimension => ({
  dimension_key: "python",
  name: "Python proficiency",
  weight: 0.22,
  must_have: false,
  level: 4,
  confidence: 0.8,
  source: "llm",
  rationales: { experience: "Built several services in Python." },
  notes: ["Scored from two projects."],
  must_have_gap: false,
  evidence: [evidence("exp-0"), evidence("proj-1", { section: "projects", text: "Built Shop.", verdict: "contradicted", reason: "Dates conflict." })],
  ...extra,
});

describe("LevelPips", () => {
  it.each([1, 2, 3, 4, 5])("shows level %i as that many filled pips out of five", (level) => {
    const { container } = render(<LevelPips level={level} />);
    expect(screen.getByRole("img", { name: `Level ${level} of 5` })).toBeInTheDocument();
    expect(container.querySelectorAll('[data-pip="on"]')).toHaveLength(level);
    expect(container.querySelectorAll('[data-pip="off"]')).toHaveLength(5 - level);
    expect(screen.queryByText("Insufficient evidence")).not.toBeInTheDocument();
  });

  it.each([0, null, undefined])("shows level %s as Insufficient evidence in neutral, never as pips", (level) => {
    const { container } = render(<LevelPips level={level} />);
    const badge = screen.getByText("Insufficient evidence");
    expect(badge.className).toMatch(/tint-neutral/);
    expect(badge.className).not.toMatch(/danger|warning/);
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
    expect(container.querySelectorAll("[data-pip]")).toHaveLength(0);
  });

  it("knows which levels a person can read", () => {
    expect([0, 1, 5, null, undefined].map(hasLevel)).toEqual([false, true, true, false, false]);
  });
});

describe("dimensionMeta", () => {
  it("gives the weight and the cited claims in upper case", () => {
    expect(dimensionMeta(dimension())).toBe("Weight 22% · cites EXP-0, PROJ-1");
  });
  it("says so when no claim is cited, and when the dimension is a must-have", () => {
    expect(dimensionMeta(dimension({ evidence: [], must_have: true }))).toBe("Weight 22% · no cited claims · must have");
  });
});

describe("DimensionRow", () => {
  it("shows the name, the meta and the level, with the detail closed", () => {
    render(<ul><DimensionRow dimension={dimension()} /></ul>);
    expect(screen.getByRole("button", { name: /Python proficiency/ })).toHaveAttribute("aria-expanded", "false");
    expect(screen.getByText("Weight 22% · cites EXP-0, PROJ-1")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Level 4 of 5" })).toBeInTheDocument();
    expect(screen.queryByText("Reasoning")).not.toBeInTheDocument();
  });

  it("opens on a click and shows the reasoning, the notes and the cited evidence with verdicts", async () => {
    const user = userEvent.setup();
    render(<ul><DimensionRow dimension={dimension()} /></ul>);
    const row = screen.getByRole("button", { name: /Python proficiency/ });
    await user.click(row);
    expect(row).toHaveAttribute("aria-expanded", "true");
    const panel = document.getElementById(row.getAttribute("aria-controls") ?? "") as HTMLElement;
    expect(panel).not.toHaveAttribute("hidden");
    expect(within(panel).getByText(/Built several services in Python/)).toBeInTheDocument();
    expect(within(panel).getByText("Scored from two projects.")).toBeInTheDocument();
    expect(within(panel).getByRole("heading", { name: "Experience" })).toBeInTheDocument();
    expect(within(panel).getByText("Supported")).toBeInTheDocument();
    expect(within(panel).getByText("Contradicted")).toBeInTheDocument();
    expect(within(panel).getAllByText(/checked by cv_internal, github_repo/)).toHaveLength(2);
    await user.click(row);
    expect(row).toHaveAttribute("aria-expanded", "false");
  });

  it("opens with Enter and with Space from the keyboard", async () => {
    const user = userEvent.setup();
    render(<ul><DimensionRow dimension={dimension()} /></ul>);
    const row = screen.getByRole("button", { name: /Python proficiency/ });
    row.focus();
    await user.keyboard("{Enter}");
    expect(row).toHaveAttribute("aria-expanded", "true");
    await user.keyboard(" ");
    expect(row).toHaveAttribute("aria-expanded", "false");
  });

  it("explains a dimension without a level and without evidence, in neutral", async () => {
    const user = userEvent.setup();
    render(<ul><DimensionRow dimension={dimension({ level: null, evidence: [], rationales: {}, notes: [], name: "Cloud platforms" })} /></ul>);
    expect(screen.getByText("Insufficient evidence")).toBeInTheDocument();
    expect(screen.getByText("Weight 22% · no cited claims")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Cloud platforms/ }));
    expect(screen.getByText("No reasoning recorded.")).toBeInTheDocument();
    expect(screen.getByText("No evidence is cited for this dimension.")).toBeInTheDocument();
  });

  it("treats level 0 like a missing level", () => {
    render(<ul><DimensionRow dimension={dimension({ level: 0 })} /></ul>);
    expect(screen.getByText("Insufficient evidence")).toBeInTheDocument();
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
  });
});

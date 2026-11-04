import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import DimensionTable from "./DimensionTable.jsx";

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

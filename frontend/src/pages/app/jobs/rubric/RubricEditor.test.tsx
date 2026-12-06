import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../../../../api.js";
import { ToastProvider } from "../../../../components/ui/Toast";
import { RubricEditor } from "./RubricEditor";
import { RubricPanel } from "./RubricPanel";
import { rowChanges, toRows, weightTotal, type Rubric } from "./rubricRows";

const anchors = [1, 2, 3, 4, 5].map((level) => ({ level, description: `Level ${level}` }));
const dimension = (key: string, weight: number, extra = {}) => ({
  key,
  name: `Dim ${key}`,
  description: `About ${key}`,
  weight,
  must_have: false,
  evidence_sources: ["cv"],
  anchors,
  ...extra,
});

const rubric: Rubric = {
  id: 3,
  version: 1,
  status: "draft",
  source: "llm",
  notes: [],
  warnings: ["fairness: mentions age", "posting: vague requirements"],
  dimensions: [dimension("a", 0.5), dimension("b", 0.3), dimension("c", 0.2)],
};

afterEach(() => vi.restoreAllMocks());

describe("rubric rows", () => {
  it("adds up the weights", () => {
    expect(weightTotal([{ weight: "50" }, { weight: "25" }, { weight: "x" }])).toBe(75);
  });

  it("names what changed in a row, and calls a row with no saved version new", () => {
    const [saved] = toRows(rubric.dimensions);
    expect(rowChanges(saved, saved)).toEqual([]);
    expect(rowChanges({ ...saved, weight: "60", must_have: true }, saved)).toEqual(["weight", "must-have"]);
    expect(rowChanges({ ...saved, anchors: ["x", ...saved.anchors.slice(1)] }, saved)).toEqual(["levels"]);
    expect(rowChanges(saved, undefined)).toBe("new");
  });
});

describe("RubricEditor", () => {
  it("shows the weight total and every warning", () => {
    render(<RubricEditor rubric={rubric} onSave={vi.fn()} />);
    expect(screen.getByTestId("weight-total")).toHaveTextContent("Weight total: 100% (scaled to 100% when you save)");
    expect(screen.getByText("fairness: mentions age")).toBeInTheDocument();
    expect(screen.getByText("posting: vague requirements")).toBeInTheDocument();
  });

  it("recomputes the total as weights change and adds or removes dimensions", async () => {
    const user = userEvent.setup();
    render(<RubricEditor rubric={rubric} onSave={vi.fn()} />);
    const weight = screen.getByLabelText("Dimension 1 weight (%)");
    await user.clear(weight);
    await user.type(weight, "100");
    expect(screen.getByTestId("weight-total")).toHaveTextContent("Weight total: 150%");
    await user.click(screen.getByRole("button", { name: "Add dimension" }));
    expect(screen.getByTestId("weight-total")).toHaveTextContent("Weight total: 160%");
    await user.click(screen.getByRole("button", { name: "Remove dimension 4" }));
    await user.click(screen.getByRole("button", { name: "Remove dimension 1" }));
    expect(screen.getByTestId("weight-total")).toHaveTextContent("Weight total: 50%");
  });

  it("keeps the edits visible against the saved version until they are saved", async () => {
    const user = userEvent.setup();
    render(<RubricEditor rubric={rubric} onSave={vi.fn()} />);
    expect(screen.queryByText(/Edited:/)).not.toBeInTheDocument();
    await user.clear(screen.getByLabelText("Dimension 2 weight (%)"));
    await user.type(screen.getByLabelText("Dimension 2 weight (%)"), "40");
    expect(screen.getByText("Edited: weight")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Add dimension" }));
    expect(screen.getByText("New")).toBeInTheDocument();
  });

  it("toggles must-have and edits a level description, then saves all five levels", async () => {
    const onSave = vi.fn();
    const user = userEvent.setup();
    render(<RubricEditor rubric={rubric} onSave={onSave} />);
    await user.click(screen.getByRole("switch", { name: "Dimension 1 must have" }));
    expect(screen.getByRole("switch", { name: "Dimension 1 must have" })).toHaveAttribute("aria-checked", "true");
    const level3 = screen.getByLabelText("Dimension 1 level 3");
    await user.clear(level3);
    await user.type(level3, "Shipped one service");
    await user.click(screen.getByRole("button", { name: "Save changes" }));
    const payload = onSave.mock.calls[0][0];
    expect(payload.dimensions[0].must_have).toBe(true);
    expect(payload.dimensions[0].anchors).toHaveLength(5);
    expect(payload.dimensions[0].anchors[2]).toEqual({ level: 3, description: "Shipped one service" });
  });

  it("shows each weight in percent and saves it as the fraction the server expects", async () => {
    const onSave = vi.fn();
    const user = userEvent.setup();
    render(<RubricEditor rubric={{ ...rubric, dimensions: [dimension("a", 0.2667), dimension("b", 0.7333)] }} onSave={onSave} />);
    expect(screen.getByLabelText("Dimension 1 weight (%)")).toHaveValue(26.67);
    expect(screen.getByLabelText("Dimension 2 weight (%)")).toHaveValue(73.33);
    expect(screen.getByTestId("weight-total")).toHaveTextContent("Weight total: 100%");
    expect(screen.queryByDisplayValue("0.2667")).not.toBeInTheDocument();
    await user.clear(screen.getByLabelText("Dimension 1 weight (%)"));
    await user.type(screen.getByLabelText("Dimension 1 weight (%)"), "30");
    await user.click(screen.getByRole("button", { name: "Save changes" }));
    const [first, second] = onSave.mock.calls[0][0].dimensions;
    expect(first.weight).toBeCloseTo(0.3, 6);
    expect(second.weight).toBeCloseTo(0.7333, 6);
  });

  it("cannot save a total weight of zero, and says why", async () => {
    const user = userEvent.setup();
    render(<RubricEditor rubric={{ ...rubric, dimensions: [dimension("a", 1)] }} onSave={vi.fn()} />);
    await user.clear(screen.getByLabelText("Dimension 1 weight (%)"));
    await user.type(screen.getByLabelText("Dimension 1 weight (%)"), "0");
    expect(screen.getByText("Give at least one dimension a weight")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save changes" })).toBeDisabled();
  });

  it("names the evidence sources in words, and still saves their codes", async () => {
    const onSave = vi.fn();
    const user = userEvent.setup();
    render(<RubricEditor rubric={{ ...rubric, dimensions: [dimension("a", 1)] }} onSave={onSave} />);
    for (const label of ["CV", "Links", "Code repositories", "Publications", "Certifications", "Interview"]) {
      expect(screen.getByRole("checkbox", { name: `Dimension 1 evidence from ${label}` })).toBeInTheDocument();
    }
    expect(screen.queryByText("code_repos")).not.toBeInTheDocument();
    await user.click(screen.getByRole("checkbox", { name: "Dimension 1 evidence from Code repositories" }));
    await user.click(screen.getByRole("button", { name: "Save changes" }));
    expect(onSave.mock.calls[0][0].dimensions[0].evidence_sources).toEqual(["cv", "code_repos"]);
  });

  it("is read-only for an approved rubric", () => {
    render(<RubricEditor rubric={{ ...rubric, status: "approved" }} readOnly onSave={vi.fn()} />);
    expect(screen.getByLabelText("Dimension 1 name")).toHaveAttribute("readonly");
    expect(screen.queryByRole("button", { name: "Save changes" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Remove dimension/ })).not.toBeInTheDocument();
  });
});

describe("RubricPanel", () => {
  it("approves a draft only after the confirmation, and says so", async () => {
    vi.spyOn(api, "rubrics").mockResolvedValue([{ id: 3, version: 1, status: "draft", source: "llm" }] as never);
    const one = vi.spyOn(api, "rubric").mockResolvedValue(rubric as never);
    vi.spyOn(api, "approveRubric").mockResolvedValue({} as never);
    const user = userEvent.setup();
    render(
      <ToastProvider>
        <RubricPanel jobId={1} jobStatus="draft" />
      </ToastProvider>
    );
    await user.click(await screen.findByRole("button", { name: "Approve" }));
    expect(api.approveRubric).not.toHaveBeenCalled();
    const dialog = screen.getByRole("dialog", { name: "Approve this rubric" });
    one.mockResolvedValue({ ...rubric, status: "approved", approved_by: "Rafia", approved_at: "2026-11-01" } as never);
    await user.click(within(dialog).getByRole("button", { name: "Confirm approval" }));
    await waitFor(() => expect(api.approveRubric).toHaveBeenCalledWith(3));
    expect(await screen.findByText("Rubric approved")).toBeInTheDocument();
    expect(await screen.findByText(/approved by Rafia/)).toBeInTheDocument();
  });

  it("shows the status and the source as labels, never the raw values", async () => {
    vi.spyOn(api, "rubrics").mockResolvedValue([{ id: 3, version: 1, status: "draft", source: "llm" }] as never);
    vi.spyOn(api, "rubric").mockResolvedValue(rubric as never);
    render(
      <ToastProvider>
        <RubricPanel jobId={1} jobStatus="draft" />
      </ToastProvider>
    );
    expect(await screen.findByTitle(/local model/)).toHaveTextContent("Suggested");
    expect(screen.getByText("Draft")).toBeInTheDocument();
    expect(screen.getByRole("option", { name: "v1 (Draft)" })).toBeInTheDocument();
    expect(screen.queryByText(/llm/)).not.toBeInTheDocument();
    expect(screen.queryByText(/source:/)).not.toBeInTheDocument();
  });

  it("offers to generate a rubric when there is none", async () => {
    vi.spyOn(api, "rubrics").mockResolvedValue([] as never);
    render(
      <ToastProvider>
        <RubricPanel jobId={1} jobStatus="draft" />
      </ToastProvider>
    );
    expect(await screen.findByRole("button", { name: "Generate rubric" })).toBeEnabled();
    expect(screen.getByText(/No rubric yet/)).toBeInTheDocument();
  });

  it("highlights a sparse posting without blocking approval and hides the badge otherwise", async () => {
    vi.spyOn(api, "rubrics").mockResolvedValue([{ id: 3, version: 1, status: "draft", source: "fallback" }] as never);
    const sparseRubric: Rubric = {
      ...rubric,
      source: "fallback",
      warnings: [
        "sparse: This draft was generated from a sparse job posting; review and clarify requirements before approving.",
        "clarification: Which core tools are mandatory for this role?",
      ],
    };
    const one = vi.spyOn(api, "rubric").mockResolvedValue(sparseRubric as never);
    render(
      <ToastProvider>
        <RubricPanel jobId={1} jobStatus="draft" />
      </ToastProvider>
    );
    expect(await screen.findByText("Sparse posting")).toBeInTheDocument();
    expect(screen.getByText(/clarification: Which core tools/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Approve" })).toBeEnabled();

    one.mockResolvedValueOnce(rubric as never);
    render(
      <ToastProvider>
        <RubricPanel jobId={2} jobStatus="draft" />
      </ToastProvider>
    );
    await waitFor(() => expect(screen.getAllByRole("button", { name: "Approve" })).toHaveLength(2));
    expect(screen.getAllByText("Sparse posting")).toHaveLength(1);
  });
});

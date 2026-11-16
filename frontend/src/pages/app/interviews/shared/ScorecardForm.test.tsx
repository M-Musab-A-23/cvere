import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../../../../api.js";
import { ScorecardForm } from "./ScorecardForm";

const DIMS = [
  {
    key: "backend",
    name: "Backend",
    description: "Server-side work.",
    anchors: [
      { level: 1, description: "Basic" },
      { level: 3, description: "Solid" },
    ],
  },
];

beforeEach(() => {
  vi.spyOn(api, "saveScorecard").mockResolvedValue({} as never);
  vi.spyOn(api, "submitScorecard").mockResolvedValue({ submitted: true, warnings: [] } as never);
});
afterEach(() => vi.restoreAllMocks());

async function fillIn() {
  await userEvent.click(screen.getByRole("radio", { name: "Backend level 3" }));
  await userEvent.click(screen.getByRole("radio", { name: "Yes" }));
}

describe("ScorecardForm", () => {
  it("cannot be submitted until every dimension and the recommendation are answered", async () => {
    render(<ScorecardForm bookingId={5} dimensions={DIMS} autosaveDelay={10} />);
    const submit = screen.getByRole("button", { name: "Submit scorecard" });
    expect(submit).toBeDisabled();
    expect(screen.getByText(/Still needed: Backend, the overall recommendation/)).toBeInTheDocument();
    await fillIn();
    expect(submit).toBeEnabled();
    expect(screen.queryByText(/Still needed/)).not.toBeInTheDocument();
  });

  it("accepts not assessed as an answer", async () => {
    render(<ScorecardForm bookingId={5} dimensions={DIMS} autosaveDelay={10} />);
    await userEvent.click(screen.getByRole("radio", { name: "Backend not assessed" }));
    await userEvent.click(screen.getByRole("radio", { name: "Strong no" }));
    expect(screen.getByRole("button", { name: "Submit scorecard" })).toBeEnabled();
  });

  it("saves the draft on its own after a pause and says so", async () => {
    render(<ScorecardForm bookingId={5} dimensions={DIMS} autosaveDelay={10} />);
    await fillIn();
    await waitFor(() => expect(api.saveScorecard).toHaveBeenCalled());
    await waitFor(() => expect(screen.getByRole("status", { name: "Save status" })).toHaveTextContent("Saved"));
  });

  it("saves, submits and reports the outcome", async () => {
    const onSubmitted = vi.fn();
    render(<ScorecardForm bookingId={5} dimensions={DIMS} kitId={9} onSubmitted={onSubmitted} autosaveDelay={10} />);
    await fillIn();
    await userEvent.click(screen.getByRole("button", { name: "Submit scorecard" }));
    await waitFor(() => expect(onSubmitted).toHaveBeenCalled());
    expect(api.submitScorecard).toHaveBeenCalledWith(5, { confirm: false, kitId: 9 });
  });

  it("shows a bias-check warning and submits only after Submit anyway", async () => {
    const submit = vi
      .spyOn(api, "submitScorecard")
      .mockResolvedValueOnce({
        submitted: false,
        message: "Some wording may be biased.",
        warnings: [{ where: "summary", term: "young", kind: "age" }],
      } as never)
      .mockResolvedValueOnce({ submitted: true, warnings: [] } as never);
    const onSubmitted = vi.fn();
    render(<ScorecardForm bookingId={5} dimensions={DIMS} onSubmitted={onSubmitted} autosaveDelay={10} />);
    await fillIn();
    await userEvent.click(screen.getByRole("button", { name: "Submit scorecard" }));
    expect(await screen.findByText("Some wording may be biased.")).toBeInTheDocument();
    expect(screen.getByText(/summary: .young. \(age\)/)).toBeInTheDocument();
    expect(onSubmitted).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "Submit anyway" }));
    await waitFor(() => expect(onSubmitted).toHaveBeenCalled());
    expect(submit).toHaveBeenLastCalledWith(5, { confirm: true, kitId: undefined });
  });

  it("locks a submitted scorecard", () => {
    render(
      <ScorecardForm
        bookingId={5}
        dimensions={DIMS}
        saved={{ status: "submitted", ratings: { backend: { level: 3, not_assessed: false, notes: "" } }, recommendation: "yes" }}
      />
    );
    expect(screen.getByRole("radio", { name: "Backend level 3" })).toBeDisabled();
    expect(screen.queryByRole("button", { name: "Submit scorecard" })).not.toBeInTheDocument();
    expect(screen.getByText("Submitted and locked")).toBeInTheDocument();
    expect(screen.getByText("Only an admin can unlock it.")).toBeInTheDocument();
  });

  it("shows a submit error as an alert", async () => {
    vi.spyOn(api, "submitScorecard").mockRejectedValue(new Error("Not your interview"));
    render(<ScorecardForm bookingId={5} dimensions={DIMS} autosaveDelay={10} />);
    await fillIn();
    await act(async () => {
      await userEvent.click(screen.getByRole("button", { name: "Submit scorecard" }));
    });
    expect(await screen.findByRole("alert")).toHaveTextContent("Not your interview");
  });
});

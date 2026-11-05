import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../../../api.js";
import * as auth from "../../../auth/AuthContext.jsx";
import Approvals from "./Approvals.jsx";
import ReviewRequests from "./ReviewRequests.jsx";

function pending(extra = {}) {
  return {
    id: 5,
    application_id: 7,
    label: "CV-000007",
    candidate: "Kim Candidate",
    job_title: "Backend engineer",
    outcome: "offer",
    reason: "Strong on Python and clear in both interviews.",
    proposed_by: "Rae Recruiter",
    proposed_by_id: 2,
    proposed_at: "2026-11-10T09:00:00",
    against_panel: false,
    combined_fit: 71.2,
    panel_majority: "yes",
    recommendations: { strong_yes: 1, yes: 1, no: 0, strong_no: 0, total: 2 },
    open_issues: [{ type: "bias_lint", ref: { scorecard: 1 }, detail: "A scorecard by Ira Panel was submitted with bias-check warnings (young)." }],
    brief: { strengths: [], concerns: [] },
    weights: { interview: 0.6, cv: 0.4 },
    dimensions: [
      { key: "python", name: "Python", must_have: true, cv_level: 4, cv_confidence: 0.8, interview: [], interview_mean: null, disagree: false, combined_level: 4, combined_source: "CV" },
    ],
    ...extra,
  };
}

function renderApprovals(userId = 1) {
  vi.spyOn(auth, "useAuth").mockReturnValue({ user: { id: userId, role: "admin", full_name: "Ada Admin" } });
  return render(
    <MemoryRouter>
      <Approvals />
    </MemoryRouter>
  );
}

afterEach(() => vi.restoreAllMocks());

describe("Approvals", () => {
  it("lists the pending offers with the packet summary", async () => {
    vi.spyOn(api, "pendingDecisions").mockResolvedValue([pending({ against_panel: true })]);
    renderApprovals();
    const offer = await screen.findByRole("article", { name: "Offer for CV-000007" });
    expect(within(offer).getByText("Rae Recruiter")).toBeInTheDocument();
    expect(within(offer).getByText("Against panel")).toBeInTheDocument();
    expect(within(offer).getByText(/Strong on Python/)).toBeInTheDocument();
    expect(within(offer).getByText(/bias-check warnings/)).toBeInTheDocument();
    expect(within(offer).getByRole("link", { name: "Kim Candidate" })).toHaveAttribute(
      "href",
      "/recruiter/applications/7?tab=decision"
    );
  });

  it("approves an offer, with or without a note", async () => {
    vi.spyOn(api, "pendingDecisions").mockResolvedValue([pending()]);
    vi.spyOn(api, "approveDecision").mockResolvedValue({});
    const user = userEvent.setup();
    renderApprovals();
    await user.type(await screen.findByLabelText(/Note/), "Go ahead.");
    await user.click(screen.getByRole("button", { name: "Approve the offer" }));
    await waitFor(() => expect(api.approveDecision).toHaveBeenCalledWith(5, "Go ahead."));
    expect(api.pendingDecisions).toHaveBeenCalledTimes(2); // reloaded
  });

  it("returns an offer only with a note of ten characters", async () => {
    vi.spyOn(api, "pendingDecisions").mockResolvedValue([pending()]);
    vi.spyOn(api, "returnDecision").mockResolvedValue({});
    const user = userEvent.setup();
    renderApprovals();
    const back = await screen.findByRole("button", { name: "Return with a note" });
    expect(back).toBeDisabled();
    await user.type(screen.getByLabelText(/Note/), "short");
    expect(back).toBeDisabled();
    await user.type(screen.getByLabelText(/Note/), " but long enough");
    expect(back).toBeEnabled();
    await user.click(back);
    await waitFor(() => expect(api.returnDecision).toHaveBeenCalledWith(5, "short but long enough"));
  });

  it("does not let an admin approve their own offer", async () => {
    vi.spyOn(api, "pendingDecisions").mockResolvedValue([pending({ proposed_by_id: 1 })]);
    renderApprovals(1);
    expect(await screen.findByText(/You proposed this offer, so another admin has to approve it/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Approve the offer" })).not.toBeInTheDocument();
  });

  it("shows the server's refusal and says so when nothing is waiting", async () => {
    vi.spyOn(api, "pendingDecisions").mockResolvedValue([pending()]);
    vi.spyOn(api, "approveDecision").mockRejectedValue(new Error("This offer is not waiting for approval"));
    const user = userEvent.setup();
    renderApprovals();
    await user.click(await screen.findByRole("button", { name: "Approve the offer" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("not waiting for approval");
  });

  it("has an empty state", async () => {
    vi.spyOn(api, "pendingDecisions").mockResolvedValue([]);
    renderApprovals();
    expect(await screen.findByText("No offers are waiting")).toBeInTheDocument();
  });
});

describe("ReviewRequests", () => {
  const request = (extra = {}) => ({
    id: 3,
    application_id: 9,
    label: "CV-000009",
    candidate: "Lee Candidate",
    job_title: "Backend engineer",
    message: "I think the panel missed my project work.",
    status: "open",
    created_at: "2026-11-12T08:00:00",
    outcome: null,
    response: null,
    ...extra,
  });

  it("resolves a request only with a response of twenty characters", async () => {
    vi.spyOn(api, "reviewRequests").mockResolvedValue([request()]);
    vi.spyOn(api, "resolveReview").mockResolvedValue({});
    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <ReviewRequests />
      </MemoryRouter>
    );
    expect(await screen.findByText(/missed my project work/)).toBeInTheDocument();
    const resolve = screen.getByRole("button", { name: "Resolve the request" });
    expect(resolve).toBeDisabled();
    await user.type(screen.getByLabelText(/Response to the candidate/), "Too short.");
    expect(resolve).toBeDisabled();
    await user.type(screen.getByLabelText(/Response to the candidate/), " A second person re-read the interviews.");
    await user.click(resolve);
    await waitFor(() =>
      expect(api.resolveReview).toHaveBeenCalledWith(3, "upheld", "Too short. A second person re-read the interviews.")
    );
  });

  it("can change the outcome, which says what happens next", async () => {
    vi.spyOn(api, "reviewRequests").mockResolvedValue([request({ message: null })]);
    vi.spyOn(api, "resolveReview").mockResolvedValue({});
    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <ReviewRequests />
      </MemoryRouter>
    );
    expect(await screen.findByText("The candidate left no message.")).toBeInTheDocument();
    await user.click(screen.getByRole("radio", { name: /Changed/ }));
    expect(screen.getByText(/record a new decision in the usual way/)).toBeInTheDocument();
    await user.type(screen.getByLabelText(/Response to the candidate/), "We will look at the interviews again.");
    await user.click(screen.getByRole("button", { name: "Resolve the request" }));
    await waitFor(() => expect(api.resolveReview).toHaveBeenCalledWith(3, "changed", "We will look at the interviews again."));
  });

  it("shows resolved requests with their outcome when all are listed", async () => {
    vi.spyOn(api, "reviewRequests").mockResolvedValue([
      request({ status: "resolved", outcome: "upheld", response: "We re-read the interviews.", resolved_by: "Ada Admin" }),
    ]);
    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <ReviewRequests />
      </MemoryRouter>
    );
    await user.selectOptions(screen.getByLabelText("Which requests"), "all");
    await waitFor(() => expect(api.reviewRequests).toHaveBeenCalledWith("all"));
    expect(await screen.findByText(/We re-read the interviews/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Resolve the request" })).not.toBeInTheDocument();
  });

  it("has an empty state", async () => {
    vi.spyOn(api, "reviewRequests").mockResolvedValue([]);
    render(
      <MemoryRouter>
        <ReviewRequests />
      </MemoryRouter>
    );
    expect(await screen.findByText("No review requests")).toBeInTheDocument();
  });
});

import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../../../api.js";
import { DashboardProvider } from "../../../components/app/DashboardData";
import { ToastProvider } from "../../../components/ui/Toast";
import { signInAs } from "../testing";
import Approvals from "./Approvals";

const offer = (id: number, proposerId: number, extra = {}) => ({
  id,
  application_id: 10 + id,
  label: `CV-0000${10 + id}`,
  candidate: "Jane Doe",
  job_title: "Backend engineer",
  proposed_by: proposerId === 1 ? "Ada Admin" : "Rae Recruiter",
  proposed_by_id: proposerId,
  proposed_at: "2026-11-10T09:00:00",
  reason: "Strong on Python and clear in both interviews.",
  against_panel: false,
  combined_fit: 61.5,
  cv_fit: 52,
  recommendations: { strong_yes: 1, yes: 1, no: 0, strong_no: 0 },
  panel_majority: "yes",
  dimensions: [],
  open_issues: [],
  brief: null,
  ...extra,
});

function show() {
  return render(
    <MemoryRouter>
      <DashboardProvider enabled>
        <ToastProvider>
          <Approvals />
        </ToastProvider>
      </DashboardProvider>
    </MemoryRouter>
  );
}

beforeEach(() => {
  signInAs("admin", { id: 1 });
  vi.spyOn(api, "dashboard").mockResolvedValue({ jobs: [], attention: {} } as never);
});
afterEach(() => vi.restoreAllMocks());

describe("Approvals", () => {
  it("shows a skeleton while loading", () => {
    vi.spyOn(api, "pendingDecisions").mockReturnValue(new Promise(() => undefined));
    show();
    expect(screen.getByRole("status", { name: "Loading approvals" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1, name: "Approvals" })).toBeInTheDocument();
  });

  it("shows an error and loads again at once on retry", async () => {
    const spy = vi.spyOn(api, "pendingDecisions").mockRejectedValueOnce(new Error("Boom"));
    const user = userEvent.setup();
    show();
    expect(await screen.findByText("Boom")).toBeInTheDocument();
    spy.mockReturnValue(new Promise(() => undefined));
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(screen.getByRole("status", { name: "Loading approvals" })).toBeInTheDocument();
  });

  it("says when no offer is waiting", async () => {
    vi.spyOn(api, "pendingDecisions").mockResolvedValue([] as never);
    show();
    expect(await screen.findByText("No offers are waiting")).toBeInTheDocument();
  });

  it("shows the proposer and the code, never the name", async () => {
    vi.spyOn(api, "pendingDecisions").mockResolvedValue([offer(1, 2)] as never);
    show();
    const card = await screen.findByRole("article", { name: "Offer for CV-000011" });
    expect(card).toHaveTextContent("proposed by Rae Recruiter");
    expect(card).not.toHaveTextContent("Jane Doe");
  });

  it("blocks the proposer from approving their own offer, and explains why", async () => {
    vi.spyOn(api, "pendingDecisions").mockResolvedValue([offer(1, 1)] as never);
    show();
    const card = await screen.findByRole("article", { name: "Offer for CV-000011" });
    expect(within(card).getByText("You proposed this offer, so another admin has to approve it.")).toBeInTheDocument();
    expect(within(card).queryByRole("button", { name: "Approve the offer" })).not.toBeInTheDocument();
    expect(within(card).queryByRole("button", { name: "Return with a note" })).not.toBeInTheDocument();
  });

  it("lets a second admin approve, then updates the list and the sidebar count", async () => {
    const pending = vi.spyOn(api, "pendingDecisions").mockResolvedValue([offer(1, 2)] as never);
    vi.spyOn(api, "approveDecision").mockResolvedValue({} as never);
    const user = userEvent.setup();
    show();
    const card = await screen.findByRole("article", { name: "Offer for CV-000011" });
    await waitFor(() => expect(api.dashboard).toHaveBeenCalledTimes(1));
    await user.click(within(card).getByRole("button", { name: "Approve the offer" }));
    const dialog = screen.getByRole("dialog", { name: "Approve the offer for CV-000011" });
    pending.mockResolvedValue([] as never);
    await user.click(within(dialog).getByRole("button", { name: "Approve the offer" }));
    await waitFor(() => expect(api.approveDecision).toHaveBeenCalledWith(1, ""));
    expect(await screen.findByText("No offers are waiting")).toBeInTheDocument();
    await waitFor(() => expect(api.dashboard).toHaveBeenCalledTimes(2));
    expect(screen.getByText("Offer for CV-000011 approved")).toBeInTheDocument();
  });

  it("needs a note to return an offer", async () => {
    vi.spyOn(api, "pendingDecisions").mockResolvedValue([offer(1, 2)] as never);
    vi.spyOn(api, "returnDecision").mockResolvedValue({} as never);
    const user = userEvent.setup();
    show();
    const card = await screen.findByRole("article", { name: "Offer for CV-000011" });
    await user.click(within(card).getByRole("button", { name: "Return with a note" }));
    const dialog = screen.getByRole("dialog", { name: "Return the offer for CV-000011" });
    await user.click(within(dialog).getByRole("button", { name: "Return with a note" }));
    expect(api.returnDecision).not.toHaveBeenCalled();
    expect(within(dialog).getByText(/Write a note of at least 10 characters/)).toBeInTheDocument();
    await user.type(within(dialog).getByLabelText(/Note/), "The salary band needs a check first.");
    await user.click(within(dialog).getByRole("button", { name: "Return with a note" }));
    await waitFor(() => expect(api.returnDecision).toHaveBeenCalledWith(1, "The salary band needs a check first."));
  });

  it("shows the server's refusal in the dialog", async () => {
    vi.spyOn(api, "pendingDecisions").mockResolvedValue([offer(1, 2)] as never);
    vi.spyOn(api, "approveDecision").mockRejectedValue(new Error("You proposed this decision"));
    const user = userEvent.setup();
    show();
    await user.click(within(await screen.findByRole("article")).getByRole("button", { name: "Approve the offer" }));
    const dialog = screen.getByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: "Approve the offer" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("You proposed this decision");
  });
});

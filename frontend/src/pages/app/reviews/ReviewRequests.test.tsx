import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../../../api.js";
import { DashboardProvider } from "../../../components/app/DashboardData";
import { ToastProvider } from "../../../components/ui/Toast";
import { signInAs } from "../testing";
import ReviewRequests from "./ReviewRequests";

const request = (id: number, extra = {}) => ({
  id,
  application_id: 20 + id,
  label: `CV-0000${20 + id}`,
  candidate: "Jane Doe",
  job_title: "Backend engineer",
  created_at: "2026-11-12T09:00:00",
  message: "I have built more APIs since the course.",
  status: "open",
  ...extra,
});

function show() {
  return render(
    <MemoryRouter>
      <DashboardProvider enabled>
        <ToastProvider>
          <ReviewRequests />
        </ToastProvider>
      </DashboardProvider>
    </MemoryRouter>
  );
}

beforeEach(() => {
  signInAs("recruiter");
  vi.spyOn(api, "dashboard").mockResolvedValue({ jobs: [], attention: {} } as never);
});
afterEach(() => vi.restoreAllMocks());

describe("ReviewRequests", () => {
  it("shows a skeleton while loading", () => {
    vi.spyOn(api, "reviewRequests").mockReturnValue(new Promise(() => undefined));
    show();
    expect(screen.getByRole("status", { name: "Loading review requests" })).toBeInTheDocument();
  });

  it("shows an error and loads again at once on retry", async () => {
    const spy = vi.spyOn(api, "reviewRequests").mockRejectedValueOnce(new Error("Boom"));
    const user = userEvent.setup();
    show();
    expect(await screen.findByText("Boom")).toBeInTheDocument();
    spy.mockReturnValue(new Promise(() => undefined));
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(screen.getByRole("status", { name: "Loading review requests" })).toBeInTheDocument();
  });

  it("says when there are no requests", async () => {
    vi.spyOn(api, "reviewRequests").mockResolvedValue([] as never);
    show();
    expect(await screen.findByText("No review requests")).toBeInTheDocument();
  });

  it("shows the request by code with the candidate's message", async () => {
    vi.spyOn(api, "reviewRequests").mockResolvedValue([request(1)] as never);
    show();
    const card = await screen.findByRole("article", { name: "Review request for CV-000021" });
    expect(card).toHaveTextContent("I have built more APIs since the course.");
    expect(card).not.toHaveTextContent("Jane Doe");
  });

  it("needs a response before it resolves, then updates the list and the sidebar count", async () => {
    const list = vi.spyOn(api, "reviewRequests").mockResolvedValue([request(1)] as never);
    vi.spyOn(api, "resolveReview").mockResolvedValue({} as never);
    const user = userEvent.setup();
    show();
    const card = await screen.findByRole("article", { name: "Review request for CV-000021" });
    await waitFor(() => expect(api.dashboard).toHaveBeenCalledTimes(1));
    const resolve = within(card).getByRole("button", { name: "Resolve the request" });
    expect(resolve).toBeDisabled();
    await user.type(within(card).getByLabelText("Response to the candidate"), "Too short");
    expect(resolve).toBeDisabled();
    await user.type(within(card).getByLabelText("Response to the candidate"), ", but now it is long enough to send.");
    await user.click(within(card).getByRole("radio", { name: /Changed/ }));
    list.mockResolvedValue([] as never);
    await user.click(resolve);
    await waitFor(() => expect(api.resolveReview).toHaveBeenCalledWith(1, "changed", "Too short, but now it is long enough to send."));
    expect(await screen.findByText("No review requests")).toBeInTheDocument();
    await waitFor(() => expect(api.dashboard).toHaveBeenCalledTimes(2));
  });

  it("shows all requests, including resolved ones, when asked", async () => {
    const list = vi.spyOn(api, "reviewRequests").mockResolvedValue([] as never);
    const user = userEvent.setup();
    show();
    await screen.findByText("No review requests");
    list.mockResolvedValue([request(2, { status: "resolved", outcome: "upheld", resolved_by: "Rae", response: "The decision stands." })] as never);
    await user.click(screen.getByRole("radio", { name: "All" }));
    await waitFor(() => expect(list).toHaveBeenLastCalledWith("all"));
    const card = await screen.findByRole("article", { name: "Review request for CV-000022" });
    expect(card).toHaveTextContent("Upheld");
    expect(card).toHaveTextContent("by Rae: The decision stands.");
  });
});

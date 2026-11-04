import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import VerdictBadge from "../../components/VerdictBadge.jsx";
import { api } from "../../api.js";
import VerificationTab from "./VerificationTab.jsx";

const result = (verifier, verdict, extra = {}) => ({
  verifier,
  needs_network: verifier !== "date_consistency",
  verdict,
  confidence: 0.9,
  reason: `${verifier} reason`,
  evidence: [],
  notes: [],
  checked_at: "2026-11-04T10:00:00",
  ...extra,
});

const claim = (claim_id, text, verdict, results) => ({
  claim_id,
  kind: "project",
  section: "projects",
  text,
  verdict,
  results,
});

const done = {
  status: "done",
  mode: "online",
  started_at: "2026-11-04T10:00:00",
  finished_at: "2026-11-04T10:00:20",
  error: null,
  counts: { checks: 4, supported: 2, partly_supported: 0, contradicted: 1, unverifiable: 1, externally_supported: 2 },
  claims: [
    claim("proj-0", "Built a project called Shop.", "supported", [
      result("github_repo", "supported", {
        reason: "jane owns jane/shop, with 12 commits.",
        evidence: [{ url: "https://github.com/jane/shop", snippet: "12 commits in jane/shop." }],
      }),
    ]),
    claim("proj-1", "Built a project called Flask clone.", "contradicted", [
      result("github_repo", "contradicted", { reason: "jane is not among its 3 contributors." }),
    ]),
    claim("skill-rust", "Lists the skill Rust.", "unverifiable", [
      result("skill_from_code", "unverifiable", { reason: "Not found in the candidate's repositories." }),
    ]),
    claim("skill-go", "Lists the skill Go.", "unverifiable", []),
  ],
  requests: [
    { at: "2026-11-04T10:00:01", verifier: "github_profile", domain: "api.github.com", path: "/users/jane", status: 200, elapsed_ms: 120, cached: false },
    { at: "2026-11-04T10:00:02", verifier: "github_repo", domain: "api.github.com", path: "/repos/jane/shop", status: 200, elapsed_ms: 80, cached: true },
  ],
};

const claimItems = () =>
  within(screen.getByRole("list", { name: "Checked claims" }))
    .getAllByRole("listitem")
    .filter((li) => li.className === "verification-claim");

describe("VerificationTab", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(api, "verification").mockResolvedValue(done);
  });
  afterEach(() => vi.useRealTimers());

  it("lists each checked claim with verdict, verifier, reason and evidence links that open in a new tab", async () => {
    render(<VerificationTab applicationId="7" />);
    await screen.findByRole("list", { name: "Checked claims" });
    const items = claimItems();
    expect(items).toHaveLength(3);
    expect(within(items[0]).getAllByText("Supported")).toHaveLength(2);
    expect(within(items[0]).getByText("GitHub repository")).toBeInTheDocument();
    expect(within(items[0]).getByText(/owns jane\/shop/)).toBeInTheDocument();
    const link = within(items[0]).getByRole("link", { name: "https://github.com/jane/shop" });
    expect(link).toHaveAttribute("target", "_blank");
    expect(link.getAttribute("rel")).toContain("noopener");
    expect(within(items[1]).getAllByText("Contradicted")).toHaveLength(2);
    expect(within(items[2]).getAllByText("Unverifiable")).toHaveLength(2);
    // a claim nobody checked is not listed
    expect(screen.queryByText("Lists the skill Go.")).not.toBeInTheDocument();
  });

  it("shows the mode used and the counts of checks by result", async () => {
    render(<VerificationTab applicationId="7" />);
    expect(await screen.findByTestId("verification-summary")).toHaveTextContent(/Online/);
    expect(screen.getByTestId("verification-counts")).toHaveTextContent(
      "4 checks: 2 supported, 0 partly supported, 1 contradicted, 1 unverifiable. 2 claims confirmed by an outside source."
    );
  });

  it("marks only externally supported results as verified", async () => {
    const { container } = render(<VerificationTab applicationId="7" />);
    await screen.findByRole("list", { name: "Checked claims" });
    expect(container.querySelectorAll(".badge--verified")).toHaveLength(1);
  });

  it("keeps the request log in a collapsed section with domain, path and status, never a query", async () => {
    render(<VerificationTab applicationId="7" />);
    const summary = await screen.findByText("External request log (2)");
    const details = summary.closest("details");
    expect(details).not.toHaveAttribute("open");
    expect(within(details).getByText("/users/jane")).toBeInTheDocument();
    expect(within(details).getAllByText("api.github.com")).toHaveLength(2);
    expect(within(details).getByText(/\(cached\)/)).toBeInTheDocument();
    expect(details.textContent).not.toContain("?");
  });

  it("says when verification is switched off, and that failures never count against a candidate", async () => {
    api.verification.mockResolvedValue({ ...done, status: "skipped", mode: "off", counts: {}, claims: [], requests: [] });
    const { unmount } = render(<VerificationTab applicationId="7" />);
    expect(await screen.findByText(/switched off/)).toBeInTheDocument();
    expect(screen.getByTestId("verification-summary")).toHaveTextContent(/Off: nothing was checked/);
    unmount();

    api.verification.mockResolvedValue({ ...done, status: "failed", error: "RuntimeError: boom", claims: [] });
    render(<VerificationTab applicationId="7" />);
    expect(await screen.findByText(/RuntimeError: boom/)).toBeInTheDocument();
    expect(screen.getByText(/never count against a candidate/)).toBeInTheDocument();
  });

  it("starts a re-verification from the button and reloads", async () => {
    const verify = vi.spyOn(api, "verify").mockResolvedValue({ status: "pending", mode: "online" });
    const onTick = vi.fn();
    const user = userEvent.setup();
    render(<VerificationTab applicationId="7" onTick={onTick} />);
    await user.click(await screen.findByRole("button", { name: "Re-verify" }));
    await waitFor(() => expect(verify).toHaveBeenCalledWith("7"));
    await waitFor(() => expect(api.verification.mock.calls.length).toBeGreaterThan(1));
    expect(onTick).toHaveBeenCalled();
  });

  it("shows the error when the server refuses with 409", async () => {
    vi.spyOn(api, "verify").mockRejectedValue(new Error("A verification is already in progress"));
    const user = userEvent.setup();
    render(<VerificationTab applicationId="7" />);
    await user.click(await screen.findByRole("button", { name: "Re-verify" }));
    expect(await screen.findByText("A verification is already in progress")).toBeInTheDocument();
  });

  it("polls while running, disables the button, and stops when it finishes", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    api.verification
      .mockResolvedValueOnce({ ...done, status: "running", claims: [], requests: [] })
      .mockResolvedValue(done);
    const onTick = vi.fn();
    render(<VerificationTab applicationId="7" onTick={onTick} />);
    expect(await screen.findByRole("button", { name: "Verifying…" })).toBeDisabled();
    await vi.advanceTimersByTimeAsync(3100);
    await waitFor(() => expect(screen.getByRole("button", { name: "Re-verify" })).toBeEnabled());
    const calls = api.verification.mock.calls.length;
    await vi.advanceTimersByTimeAsync(10000);
    expect(api.verification.mock.calls.length).toBe(calls);
    expect(onTick).toHaveBeenCalled();
  });

  it("handles an application that was never verified", async () => {
    api.verification.mockResolvedValue({ status: "none", claims: [], requests: [], counts: {} });
    render(<VerificationTab applicationId="7" />);
    expect(await screen.findByText("Claims have not been verified yet.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Re-verify" })).toBeEnabled();
  });

  it("can be disabled while an assessment is running", async () => {
    render(<VerificationTab applicationId="7" canVerify={false} />);
    expect(await screen.findByRole("button", { name: "Re-verify" })).toBeDisabled();
  });
});

describe("VerdictBadge", () => {
  it("shows a small verified marker only when the source is external", () => {
    const { container, rerender } = render(<VerdictBadge verdict="supported" />);
    expect(container.querySelector(".badge--verified")).toBeNull();
    rerender(<VerdictBadge verdict="supported" external />);
    expect(container.querySelector(".badge--verified")).toHaveTextContent(/verified/);
    expect(screen.getByText("Supported")).toBeInTheDocument();
  });
});

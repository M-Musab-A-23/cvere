import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { CandidateActions } from "./CandidateActions";
import { CandidateBreadcrumb } from "./CandidateBreadcrumb";
import { CandidateNav } from "./CandidateNav";
import { CandidateTitle } from "./CandidateTitle";
import { IdentityControl } from "./IdentityControl";
import { MOVES } from "./testData";

const inRouter = (ui: React.ReactElement) => render(<MemoryRouter>{ui}</MemoryRouter>);

describe("CandidateBreadcrumb", () => {
  it("shows the job and the place in the ranking for staff", () => {
    inRouter(<CandidateBreadcrumb jobId={3} jobTitle="Backend Engineer" staff position={2} total={8} />);
    expect(screen.getByRole("link", { name: "Backend Engineer" })).toHaveAttribute("href", "/app/jobs/3/board");
    expect(screen.getByText("Ranking · 2 of 8")).toHaveAttribute("aria-current", "page");
  });

  it("says Not ranked when the candidate has no rank", () => {
    inRouter(<CandidateBreadcrumb jobId={3} jobTitle="Backend Engineer" staff position={null} total={8} />);
    expect(screen.getByText("Not ranked")).toBeInTheDocument();
  });

  it("links an interviewer to the job and shows no ranking", () => {
    inRouter(<CandidateBreadcrumb jobId={3} jobTitle="Backend Engineer" staff={false} position={null} total={0} />);
    expect(screen.getByRole("link", { name: "Backend Engineer" })).toHaveAttribute("href", "/app/jobs/3");
    expect(screen.queryByText(/Ranking|Not ranked/)).not.toBeInTheDocument();
  });
});

describe("CandidateTitle", () => {
  it("shows the heading with the tier, the stage and the suggestion", () => {
    render(<CandidateTitle heading="CV-000007" stage="shortlisted" tier="strong_match" suggested />);
    expect(screen.getByRole("heading", { level: 1, name: "CV-000007" })).toBeInTheDocument();
    expect(screen.getByText("Strong match")).toBeInTheDocument();
    expect(screen.getByText("Shortlisted")).toBeInTheDocument();
    expect(screen.getByText("Suggested")).toBeInTheDocument();
  });

  it("shows the Rejected stage in the neutral tone, not red", () => {
    render(<CandidateTitle heading="CV-000007" stage="rejected" tier={null} suggested={false} />);
    expect(screen.getByText("Rejected").className).toMatch(/tint-neutral/);
    expect(screen.getByText("Rejected").className).not.toMatch(/danger/);
  });

  it("leaves out what the candidate does not have", () => {
    render(<CandidateTitle heading="CV-000007" stage={undefined} tier={null} suggested={false} />);
    expect(screen.queryByText("Suggested")).not.toBeInTheDocument();
    expect(screen.queryByText(/match/i)).not.toBeInTheDocument();
  });

  it("shows insufficient evidence as a plain neutral badge, not a warning", () => {
    render(<CandidateTitle heading="CV-000007" stage="screened" tier="insufficient_evidence" suggested={false} />);
    expect(screen.getByText("Insufficient evidence").className).toMatch(/tint-neutral/);
  });
});

describe("IdentityControl", () => {
  const jane = { name: "Jane Doe", email: "jane@example.com", phone: "0300 1234567" };

  it("says the identity is hidden and offers to show it", async () => {
    const onReveal = vi.fn();
    render(<IdentityControl label="CV-000007" identity={null} busy={false} onReveal={onReveal} onHide={() => undefined} />);
    expect(screen.getByText("Identity hidden")).toBeInTheDocument();
    expect(screen.queryByText(/jane/i)).not.toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole("button", { name: "Show identity" }));
    expect(onReveal).toHaveBeenCalledTimes(1);
  });

  it("disables the button while the request runs", () => {
    render(<IdentityControl label="CV-000007" identity={null} busy onReveal={() => undefined} onHide={() => undefined} />);
    expect(screen.getByRole("button", { name: "Show identity" })).toBeDisabled();
  });

  it("shows the contact details and Hide identity once revealed", async () => {
    const onHide = vi.fn();
    render(<IdentityControl label="CV-000007" identity={jane} busy={false} onReveal={() => undefined} onHide={onHide} />);
    expect(screen.getByText("jane@example.com")).toBeInTheDocument();
    expect(screen.getByText("0300 1234567")).toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole("button", { name: "Hide identity" }));
    expect(onHide).toHaveBeenCalledTimes(1);
  });
});

describe("CandidateNav", () => {
  it("links to the previous and the next candidate", () => {
    inRouter(<CandidateNav previousHref="/app/candidates/6" nextHref="/app/candidates/8" />);
    expect(screen.getByRole("link", { name: "Previous candidate" })).toHaveAttribute("href", "/app/candidates/6");
    expect(screen.getByRole("link", { name: "Next candidate" })).toHaveAttribute("href", "/app/candidates/8");
  });

  it("disables a button at either end of the ranking", () => {
    inRouter(<CandidateNav previousHref={null} nextHref="/app/candidates/8" />);
    expect(screen.getByRole("link", { name: "Previous candidate" })).toHaveAttribute("aria-disabled", "true");
    expect(screen.getByRole("link", { name: "Previous candidate" })).not.toHaveAttribute("href");
    expect(screen.getByRole("link", { name: "Next candidate" })).toHaveAttribute("href");
  });
});

describe("CandidateActions", () => {
  const props = { onDecision: () => undefined, canAssess: true, assessLabel: "Re-assess", assessBusy: false, onAssess: () => undefined };

  it("shows one button per move the server allows, with shortlist first and primary", () => {
    render(<CandidateActions {...props} available={MOVES.filter((m) => m.from === "screened")} />);
    expect(screen.getAllByRole("button").map((b) => b.textContent)).toEqual(["Re-assess", "Shortlist", "Reject"]);
  });

  it("calls back with the decision when a button is pressed", async () => {
    const onDecision = vi.fn();
    render(<CandidateActions {...props} onDecision={onDecision} available={MOVES.filter((m) => m.from === "rejected")} />);
    await userEvent.setup().click(screen.getByRole("button", { name: "Undo rejection" }));
    expect(onDecision).toHaveBeenCalledWith("undo_reject");
  });

  it("disables Re-assess while it cannot start", () => {
    render(<CandidateActions {...props} canAssess={false} available={[]} />);
    expect(screen.getByRole("button", { name: "Re-assess" })).toBeDisabled();
  });
});

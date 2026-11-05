import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../../../api.js";
import DecisionTab from "./DecisionTab.jsx";
import { againstPanel, level, mentionsPanel, reasonProblem } from "./helpers.js";

function packet(extra = {}) {
  return {
    application_id: 7,
    label: "CV-000007",
    stage: "interviewed",
    can_decide: true,
    min_reason: 20,
    weights: { interview: 0.6, cv: 0.4 },
    cv_fit: 52,
    combined_fit: 61.5,
    panel_majority: "yes",
    recommendations: { strong_yes: 1, yes: 1, no: 0, strong_no: 0, total: 2 },
    dimensions: [
      {
        key: "python",
        name: "Python",
        must_have: true,
        cv_level: 4,
        cv_confidence: 0.8,
        interview: [
          { scorecard_id: 1, interviewer: "Ira Panel", level: 5 },
          { scorecard_id: 2, interviewer: "Omar Panel", level: 3 },
        ],
        interview_mean: 4,
        disagree: true,
        combined_level: 4,
        combined_source: "interview and CV",
      },
      {
        key: "sql",
        name: "SQL",
        must_have: false,
        cv_level: null,
        cv_confidence: null,
        interview: [],
        interview_mean: null,
        disagree: false,
        combined_level: null,
        combined_source: null,
      },
    ],
    open_issues: [
      { type: "interviewers_disagree", ref: { dimension: "python" }, detail: "Interviewers disagree on 'Python': levels 3 to 5." },
    ],
    brief: {
      strengths: [{ text: "Python: combined level 4 (2 interview rating(s), CV level 4 from 3 cited claim(s))", refs: [{ dimension: "python" }], kind: "strength" }],
      concerns: [{ text: "Claim proj-0 (ownership check): no interview question targeted it.", refs: [{ claim: "proj-0" }], kind: "unaddressed_claim" }],
    },
    decision: null,
    history: [],
    ...extra,
  };
}

function renderTab() {
  return render(
    <MemoryRouter>
      <DecisionTab applicationId={7} />
    </MemoryRouter>
  );
}

afterEach(() => vi.restoreAllMocks());

describe("decision helpers", () => {
  it("knows when a decision goes against the panel", () => {
    expect(againstPanel("offer", "no")).toBe(true);
    expect(againstPanel("reject", "yes")).toBe(true);
    expect(againstPanel("offer", "yes")).toBe(false);
    expect(againstPanel("reject", "no")).toBe(false);
    expect(againstPanel("hold", "no")).toBe(false);
    expect(againstPanel("offer", null)).toBe(false);
  });

  it("asks for twenty characters, and for the panel to be mentioned when going against it", () => {
    expect(reasonProblem("hold", "too short", null)).toMatch(/at least 20/);
    expect(reasonProblem("hold", "Waiting for the budget to be confirmed.", null)).toBeNull();
    expect(reasonProblem("offer", "Strong portfolio and a great take-home.", "no")).toMatch(/panel/);
    expect(reasonProblem("offer", "Against the panel: the take-home was excellent.", "no")).toBeNull();
    expect(mentionsPanel("The interviewers were split")).toBe(true);
    expect(level(null)).toBe("–");
    expect(level(4)).toBe("4");
    expect(level(3.5)).toBe("3.5");
  });
});

describe("DecisionTab", () => {
  it("shows CV, interview and combined levels side by side with the issues, counts and brief", async () => {
    vi.spyOn(api, "decisionPacket").mockResolvedValue(packet());
    renderTab();
    const table = await screen.findByRole("table", { name: "CV and interview levels" });
    const python = within(table).getByRole("row", { name: /Python/ });
    expect(within(python).getByText("Ira Panel:")).toBeInTheDocument();
    expect(within(python).getByText("Omar Panel:")).toBeInTheDocument();
    expect(within(python).getByText("Interviewers disagree")).toBeInTheDocument();
    expect(within(python).getByText("interview and CV", { exact: false })).toBeInTheDocument();
    const sql = within(table).getByRole("row", { name: /SQL/ });
    expect(within(sql).getByText("No interview rating")).toBeInTheDocument();
    expect(within(table).getByRole("row", { name: /Fit/ })).toHaveTextContent("61.5");
    expect(screen.getByText(/0.6 × interview mean \+ 0.4 × CV level/)).toBeInTheDocument();
    const issues = screen.getByRole("list", { name: "Open issues" });
    expect(within(issues).getByText(/Interviewers disagree on 'Python'/)).toBeInTheDocument();
    const recommendations = screen.getByRole("region", { name: "Recommendations" });
    expect(within(recommendations).getByText(/most interviewers said/)).toBeInTheDocument();
    const brief = screen.getByRole("region", { name: "Brief" });
    expect(within(brief).getByText(/\[dimension python\]/)).toBeInTheDocument();
    expect(within(brief).getByText(/\[claim proj-0\]/)).toBeInTheDocument();
    expect(within(brief).getByRole("link", { name: "claim" })).toHaveAttribute("href", "/recruiter/applications/7?tab=verification");
  });

  it("records a decision that agrees with the panel without any warning", async () => {
    vi.spyOn(api, "decisionPacket").mockResolvedValue(packet());
    vi.spyOn(api, "makeDecision").mockResolvedValue({ id: 1 });
    const user = userEvent.setup();
    renderTab();
    await screen.findByRole("form", { name: "Decision" });
    await user.click(screen.getByRole("radio", { name: "Make an offer" }));
    expect(screen.queryByText("This goes against the panel")).not.toBeInTheDocument();
    expect(screen.getByText(/needs the approval of an admin other than you/)).toBeInTheDocument();
    await user.type(screen.getByLabelText(/Reason/), "Strong on Python and clear in both interviews.");
    await user.click(screen.getByRole("button", { name: "Propose the offer" }));
    await waitFor(() =>
      expect(api.makeDecision).toHaveBeenCalledWith(7, {
        outcome: "offer",
        reason: "Strong on Python and clear in both interviews.",
        confirmAgainstPanel: false,
      })
    );
  });

  it("warns when an offer goes against the panel and sends nothing until it is confirmed and says so", async () => {
    vi.spyOn(api, "decisionPacket").mockResolvedValue(packet({ panel_majority: "no" }));
    vi.spyOn(api, "makeDecision").mockResolvedValue({ id: 1 });
    const user = userEvent.setup();
    renderTab();
    await screen.findByRole("form", { name: "Decision" });
    await user.click(screen.getByRole("radio", { name: "Make an offer" }));
    expect(screen.getByText("This goes against the panel")).toBeInTheDocument();
    await user.type(screen.getByLabelText(/Reason/), "The take-home was excellent and decisive.");
    await user.click(screen.getByRole("button", { name: "Propose the offer" }));
    expect(api.makeDecision).not.toHaveBeenCalled();
    expect(screen.getByText(/The reason must say that this goes against the panel/)).toBeInTheDocument();
    expect(screen.getByText("Confirm that you are going against the panel.")).toBeInTheDocument();

    await user.clear(screen.getByLabelText(/Reason/));
    await user.type(screen.getByLabelText(/Reason/), "Against the panel: the take-home was excellent.");
    await user.click(screen.getByRole("button", { name: "Propose the offer" }));
    expect(api.makeDecision).not.toHaveBeenCalled(); // still not confirmed
    await user.click(screen.getByRole("checkbox", { name: /I understand and confirm/ }));
    await user.click(screen.getByRole("button", { name: "Propose the offer" }));
    await waitFor(() =>
      expect(api.makeDecision).toHaveBeenCalledWith(7, {
        outcome: "offer",
        reason: "Against the panel: the take-home was excellent.",
        confirmAgainstPanel: true,
      })
    );
  });

  it("warns about a rejection when most interviewers said yes, and not about a hold", async () => {
    vi.spyOn(api, "decisionPacket").mockResolvedValue(packet({ panel_majority: "yes" }));
    const user = userEvent.setup();
    renderTab();
    await screen.findByRole("form", { name: "Decision" });
    await user.click(screen.getByRole("radio", { name: "Reject" }));
    expect(screen.getByText("This goes against the panel")).toBeInTheDocument();
    await user.click(screen.getByRole("radio", { name: "Put on hold" }));
    expect(screen.queryByText("This goes against the panel")).not.toBeInTheDocument();
  });

  it("shows the server's refusal", async () => {
    vi.spyOn(api, "decisionPacket").mockResolvedValue(packet());
    vi.spyOn(api, "makeDecision").mockRejectedValue(new Error("Application 7 is 'on_hold'"));
    const user = userEvent.setup();
    renderTab();
    await screen.findByRole("form", { name: "Decision" });
    await user.click(screen.getByRole("radio", { name: "Put on hold" }));
    await user.type(screen.getByLabelText(/Reason/), "Waiting for the budget to be confirmed.");
    await user.click(screen.getByRole("button", { name: "Put on hold" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("on_hold");
  });

  it("shows the history and waits for approval instead of the form once an offer is proposed", async () => {
    vi.spyOn(api, "decisionPacket").mockResolvedValue(
      packet({
        stage: "decision_pending",
        can_decide: false,
        decision: { id: 1, outcome: "offer", status: "proposed", proposed_by: "Rae Recruiter" },
        history: [
          {
            id: 1,
            outcome: "offer",
            status: "proposed",
            against_panel: true,
            proposed_by: "Rae Recruiter",
            proposed_at: "2026-11-10T09:00:00",
            reason: "Against the panel: the take-home was excellent.",
          },
        ],
      })
    );
    renderTab();
    const history = await screen.findByRole("region", { name: "Decisions so far" });
    expect(within(history).getByText("Waiting for approval")).toBeInTheDocument();
    expect(within(history).getByText("Against panel")).toBeInTheDocument();
    expect(screen.queryByRole("form", { name: "Decision" })).not.toBeInTheDocument();
    expect(screen.getByText(/waiting for approval by an admin other than Rae Recruiter/)).toBeInTheDocument();
  });

  it("releases a hold", async () => {
    vi.spyOn(api, "decisionPacket").mockResolvedValue(packet({ stage: "on_hold", can_decide: false }));
    vi.spyOn(api, "releaseHold").mockResolvedValue({});
    const user = userEvent.setup();
    renderTab();
    await user.click(await screen.findByRole("button", { name: "Release the hold" }));
    await waitFor(() => expect(api.releaseHold).toHaveBeenCalledWith(7));
  });

  it("explains that the packet needs finished interviews", async () => {
    const { ApiError } = await import("../../../api.js");
    vi.spyOn(api, "decisionPacket").mockRejectedValue(new ApiError("not yet", 409));
    renderTab();
    expect(await screen.findByText(/available once the interviews are done/)).toBeInTheDocument();
  });
});

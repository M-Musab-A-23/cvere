import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, api } from "../../../../../api.js";
import { DecisionTab } from "./DecisionTab";
import { renderWithApp } from "./testUtils";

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
    open_issues: [{ type: "interviewers_disagree", ref: { dimension: "python" }, detail: "Interviewers disagree on 'Python': levels 3 to 5." }],
    brief: {
      strengths: [{ text: "Python: combined level 4 (2 interview rating(s), CV level 4 from 3 cited claim(s))", refs: [{ dimension: "python" }], kind: "strength" }],
      concerns: [{ text: "Claim proj-0 (ownership check): no interview question targeted it.", refs: [{ claim: "proj-0" }], kind: "unaddressed_claim" }],
    },
    decision: null,
    history: [],
    ...extra,
  };
}

const proposed = {
  id: 1,
  outcome: "offer",
  status: "proposed",
  against_panel: true,
  proposed_by: "Rae Recruiter",
  proposed_at: "2026-11-10T09:00:00",
  reason: "Against the panel: the take-home was excellent.",
};

const mockPacket = (value: unknown) => vi.spyOn(api, "decisionPacket").mockResolvedValue(value as never);
const renderTab = () => renderWithApp(<DecisionTab applicationId="7" />);

/** Writes into a field in one input event, as a paste does. Typing character by character is slow
 *  when many test files run at once, and the assertions below wait on the field's value instead. */
async function fill(user: ReturnType<typeof userEvent.setup>, field: HTMLElement, text: string) {
  await user.clear(field);
  await user.click(field);
  await user.paste(text);
  await waitFor(() => expect(field).toHaveValue(text));
}

/** Picks an outcome and opens the reason dialog. */
async function choose(user: ReturnType<typeof userEvent.setup>, outcome: string, action: string) {
  await user.click(await screen.findByRole("radio", { name: outcome }));
  await user.click(screen.getByRole("button", { name: action }));
  return screen.findByRole("dialog");
}

afterEach(() => vi.restoreAllMocks());

describe("DecisionTab", () => {
  it("shows CV, interview and combined levels side by side with the issues, counts and brief", async () => {
    mockPacket(packet());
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
    expect(within(brief).getByRole("link", { name: "claim" })).toHaveAttribute("href", "/app/candidates/7?tab=verification");
  });

  it("opens with a summary: the stage, no decision yet and the next step", async () => {
    mockPacket(packet());
    renderTab();
    const summary = await screen.findByRole("region", { name: "Decision summary" });
    expect(within(summary).getByText("Interviewed")).toBeInTheDocument();
    expect(within(summary).getByText("No decision yet")).toBeInTheDocument();
    expect(within(summary).getByText("None yet")).toBeInTheDocument();
    expect(within(summary).getByTestId("next-step")).toHaveTextContent("Record a decision");
  });

  it("records a decision that agrees with the panel without any warning, and confirms it", async () => {
    mockPacket(packet());
    vi.spyOn(api, "makeDecision").mockResolvedValue({ id: 1 } as never);
    const user = userEvent.setup();
    renderTab();
    const dialog = await choose(user, "Make an offer", "Propose the offer");
    expect(within(dialog).queryByText("This goes against the panel")).not.toBeInTheDocument();
    expect(within(dialog).getByText(/needs the approval of an admin other than you/)).toBeInTheDocument();
    await fill(user, within(dialog).getByLabelText(/Reason/), "Strong on Python and clear in both interviews.");
    await user.click(within(dialog).getByRole("button", { name: "Propose the offer" }));
    await waitFor(() =>
      expect(api.makeDecision).toHaveBeenCalledWith("7", {
        outcome: "offer",
        reason: "Strong on Python and clear in both interviews.",
        confirmAgainstPanel: false,
      })
    );
    expect(await screen.findByText(/The offer was proposed/)).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });

  it("does not record a decision with a reason that is too short", async () => {
    mockPacket(packet());
    vi.spyOn(api, "makeDecision").mockResolvedValue({ id: 1 } as never);
    const user = userEvent.setup();
    renderTab();
    const dialog = await choose(user, "Put on hold", "Put on hold");
    await fill(user, within(dialog).getByLabelText(/Reason/), "Too short");
    await user.click(within(dialog).getByRole("button", { name: "Put on hold" }));
    expect(await within(dialog).findByText(/Write a reason of at least 20 characters/)).toBeInTheDocument();
    expect(api.makeDecision).not.toHaveBeenCalled();
  });

  // Issue #39: this test used to type three long reasons one key at a time and could run out of
  // time under a full parallel run. It now pastes each reason and waits for what the page shows.
  it("warns when an offer goes against the panel and sends nothing until it is confirmed and says so", async () => {
    mockPacket(packet({ panel_majority: "no" }));
    vi.spyOn(api, "makeDecision").mockResolvedValue({ id: 1 } as never);
    const user = userEvent.setup();
    renderTab();
    const dialog = await choose(user, "Make an offer", "Propose the offer");
    expect(within(dialog).getByText("This goes against the panel")).toBeInTheDocument();
    const reason = within(dialog).getByLabelText(/Reason/);
    await fill(user, reason, "The take-home was excellent and decisive.");
    await user.click(within(dialog).getByRole("button", { name: "Propose the offer" }));
    expect(await within(dialog).findByText(/The reason must say that this goes against the panel/)).toBeInTheDocument();
    expect(within(dialog).getByText("Confirm that you are going against the panel.")).toBeInTheDocument();
    expect(api.makeDecision).not.toHaveBeenCalled();

    await fill(user, reason, "Against the panel: the take-home was excellent.");
    await waitFor(() => expect(within(dialog).queryByText(/The reason must say/)).not.toBeInTheDocument());
    await user.click(within(dialog).getByRole("button", { name: "Propose the offer" }));
    expect(within(dialog).getByText("Confirm that you are going against the panel.")).toBeInTheDocument();
    expect(api.makeDecision).not.toHaveBeenCalled();

    const confirm = within(dialog).getByRole("checkbox", { name: /I understand and confirm/ });
    await user.click(confirm);
    await waitFor(() => expect(confirm).toBeChecked());
    await user.click(within(dialog).getByRole("button", { name: "Propose the offer" }));
    await waitFor(() =>
      expect(api.makeDecision).toHaveBeenCalledWith("7", {
        outcome: "offer",
        reason: "Against the panel: the take-home was excellent.",
        confirmAgainstPanel: true,
      })
    );
  });

  it("warns about a rejection when most interviewers said yes, and not about a hold", async () => {
    mockPacket(packet({ panel_majority: "yes" }));
    const user = userEvent.setup();
    renderTab();
    let dialog = await choose(user, "Reject", "Reject the candidate");
    expect(within(dialog).getByText("This goes against the panel")).toBeInTheDocument();
    expect(within(dialog).getByRole("button", { name: "Reject the candidate" }).className).toMatch(/danger/);
    await user.click(within(dialog).getByRole("button", { name: "Cancel" }));
    dialog = await choose(user, "Put on hold", "Put on hold");
    expect(within(dialog).queryByText("This goes against the panel")).not.toBeInTheDocument();
  });

  it("shows the server's refusal in the dialog", async () => {
    mockPacket(packet());
    vi.spyOn(api, "makeDecision").mockRejectedValue(new Error("Application 7 is 'on_hold'"));
    const user = userEvent.setup();
    renderTab();
    const dialog = await choose(user, "Put on hold", "Put on hold");
    await fill(user, within(dialog).getByLabelText(/Reason/), "Waiting for the budget to be confirmed.");
    await user.click(within(dialog).getByRole("button", { name: "Put on hold" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("on_hold");
  });

  it("shows the history and waits for a second admin instead of the form once an offer is proposed", async () => {
    mockPacket(packet({ stage: "decision_pending", can_decide: false, decision: proposed, history: [proposed] }));
    renderTab();
    const history = await screen.findByRole("region", { name: "Decisions so far" });
    expect(within(history).getByText("Waiting for approval")).toBeInTheDocument();
    expect(within(history).getByText("Against panel")).toBeInTheDocument();
    expect(screen.queryByRole("form", { name: "Decision" })).not.toBeInTheDocument();
    expect(screen.getByText(/waiting for approval by an admin other than Rae Recruiter/)).toBeInTheDocument();
    const summary = screen.getByRole("region", { name: "Decision summary" });
    expect(within(summary).getByTestId("next-step")).toHaveTextContent("An admin other than Rae Recruiter approves or returns the offer.");
  });

  it("lists who approved the offer and when in the summary", async () => {
    const approved = { ...proposed, status: "approved", approved_by: "Ada Admin", approved_at: "2026-11-11T10:00:00" };
    vi.spyOn(api, "offer").mockResolvedValue({ offer: null, can_send: true, defaults: {} } as never);
    mockPacket(packet({ stage: "offered", can_decide: false, decision: approved, history: [approved] }));
    renderTab();
    const summary = await screen.findByRole("region", { name: "Decision summary" });
    expect(within(summary).getByText(/Approved by Ada Admin/)).toBeInTheDocument();
    expect(within(summary).getByTestId("next-step")).toHaveTextContent("send the approved offer");
  });

  it("releases a hold and confirms it", async () => {
    mockPacket(packet({ stage: "on_hold", can_decide: false }));
    vi.spyOn(api, "releaseHold").mockResolvedValue({} as never);
    const user = userEvent.setup();
    renderTab();
    await user.click(await screen.findByRole("button", { name: "Release the hold" }));
    await waitFor(() => expect(api.releaseHold).toHaveBeenCalledWith("7"));
    expect(await screen.findByText("The hold was released")).toBeInTheDocument();
  });

  it("explains that the packet needs finished interviews", async () => {
    vi.spyOn(api, "decisionPacket").mockRejectedValue(new ApiError("not yet", 409));
    renderTab();
    expect(await screen.findByText(/available once the interviews are done/)).toBeInTheDocument();
  });

  it("shows another error with a retry that loads again at once", async () => {
    const spy = vi.spyOn(api, "decisionPacket").mockRejectedValueOnce(new ApiError("Server down", 500));
    const user = userEvent.setup();
    renderTab();
    expect(await screen.findByText("Server down")).toBeInTheDocument();
    spy.mockResolvedValue(packet() as never);
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("region", { name: "Decision summary" })).toBeInTheDocument();
  });
});

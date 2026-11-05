import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../../../api.js";
import FeedbackPanel from "./FeedbackPanel.jsx";
import OfferPanel from "./OfferPanel.jsx";

afterEach(() => vi.restoreAllMocks());

const DEFAULTS = { employment_type: "full_time", location: "Islamabad", response_days: 7 };
const sentOffer = (extra = {}) => ({
  id: 4,
  job_title: "Backend engineer",
  start_date: "2026-12-20",
  response_deadline: "2026-11-27T09:00:00",
  status: "sent",
  ...extra,
});

describe("OfferPanel", () => {
  beforeEach(() => {
    vi.spyOn(api, "offer").mockResolvedValue({ offer: null, can_send: true, defaults: DEFAULTS });
    vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:preview");
  });

  it("previews the letter before it can be sent, then sends it and gives a copyable message", async () => {
    vi.spyOn(api, "previewOffer").mockResolvedValue("blob:preview");
    vi.spyOn(api, "sendOffer").mockResolvedValue({
      offer: sentOffer(),
      link: "http://localhost:5173/status/abc",
      message: "Hello,\n\nWe would like to offer you the position.\nhttp://localhost:5173/status/abc",
    });
    const user = userEvent.setup();
    render(<OfferPanel applicationId={7} />);
    const form = await screen.findByRole("form", { name: "Offer details" });
    const send = within(form).getByRole("button", { name: "Send the offer" });
    expect(send).toBeDisabled();
    await user.type(within(form).getByLabelText(/Start date/), "2026-12-20");
    expect(send).toBeDisabled(); // not previewed yet
    expect(within(form).getByLabelText(/Employment type/)).toHaveValue("full time");
    await user.type(within(form).getByLabelText(/Compensation/), "PKR 400,000 per month");
    await user.click(within(form).getByRole("button", { name: "Preview the letter" }));
    await waitFor(() =>
      expect(api.previewOffer).toHaveBeenCalledWith(7, {
        start_date: "2026-12-20",
        employment_type: "full time",
        location: "Islamabad",
        compensation_text: "PKR 400,000 per month",
        response_days: 7,
      })
    );
    expect(await screen.findByTitle("Offer letter preview")).toHaveAttribute("src", "blob:preview");
    expect(send).toBeEnabled();
    await user.click(send);
    const message = await screen.findByRole("textbox", { name: "Message to the candidate" });
    expect(message.value).toContain("http://localhost:5173/status/abc");
    expect(screen.getByText(/Nothing is emailed/)).toBeInTheDocument();
  });

  it("shows the server's refusal of the details", async () => {
    vi.spyOn(api, "previewOffer").mockRejectedValue(new Error("The start date cannot be in the past"));
    const user = userEvent.setup();
    render(<OfferPanel applicationId={7} />);
    await user.type(await screen.findByLabelText(/Start date/), "2020-01-01");
    await user.click(screen.getByRole("button", { name: "Preview the letter" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("in the past");
  });

  it("shows a sent offer, and withdraws it only with a reason", async () => {
    api.offer.mockResolvedValue({ offer: sentOffer(), can_send: false, defaults: DEFAULTS });
    vi.spyOn(api, "withdrawOffer").mockResolvedValue({});
    const user = userEvent.setup();
    render(<OfferPanel applicationId={7} />);
    expect(await screen.findByText("Sent")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Open the letter/ })).toHaveAttribute("href", "/api/offers/4/letter");
    await user.click(screen.getByRole("button", { name: "Withdraw the offer" }));
    const confirm = screen.getByRole("button", { name: "Withdraw" });
    expect(confirm).toBeDisabled();
    await user.type(screen.getByLabelText(/Reason for withdrawing/), "The budget for the role was cut.");
    await user.click(confirm);
    await waitFor(() => expect(api.withdrawOffer).toHaveBeenCalledWith(4, "The budget for the role was cut."));
  });

  it("shows how the candidate answered", async () => {
    api.offer.mockResolvedValue({
      offer: sentOffer({ status: "declined", decline_reason: "Compensation" }),
      can_send: false,
      defaults: DEFAULTS,
    });
    render(<OfferPanel applicationId={7} />);
    expect(await screen.findByText("Declined")).toBeInTheDocument();
    expect(screen.getByText(/Reason given: Compensation/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Withdraw the offer" })).not.toBeInTheDocument();
  });
});

describe("FeedbackPanel", () => {
  const draft = (extra = {}) => ({
    id: 1,
    status: "draft",
    strengths: [
      { dimension_key: "git", name: "Git", text: "Git: your application and interviews showed relevant evidence." },
      { dimension_key: "talk", name: "Communication", text: "Communication: your application and interviews showed relevant evidence." },
    ],
    development: [
      { dimension_key: "python", name: "Python", text: "Python: we would have liked to see more evidence of a deployed Python service with tests." },
      { dimension_key: "sql", name: "SQL", text: "SQL: we would have liked to see more evidence in this area." },
    ],
    ...extra,
  });

  it("offers to prepare feedback and shows nothing to the candidate until then", async () => {
    vi.spyOn(api, "feedback").mockResolvedValue({ feedback: null, can_prepare: true });
    vi.spyOn(api, "prepareFeedback").mockResolvedValue(draft());
    const user = userEvent.setup();
    render(<FeedbackPanel applicationId={7} />);
    expect(await screen.findByText(/Nothing is shown to the candidate until you prepare/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Prepare feedback" }));
    await waitFor(() => expect(api.prepareFeedback).toHaveBeenCalledWith(7));
  });

  it("edits, saves and approves; approving needs saved changes", async () => {
    vi.spyOn(api, "feedback").mockResolvedValue({ feedback: draft(), can_prepare: true });
    vi.spyOn(api, "saveFeedback").mockResolvedValue(draft());
    vi.spyOn(api, "approveFeedback").mockResolvedValue(draft({ status: "approved" }));
    const user = userEvent.setup();
    render(<FeedbackPanel applicationId={7} />);
    const approve = await screen.findByRole("button", { name: "Approve and show to the candidate" });
    expect(approve).toBeEnabled();
    const box = screen.getByLabelText("Development area: SQL");
    await user.clear(box);
    await user.type(box, "SQL: we would have liked to see more evidence of designing schemas.");
    expect(approve).toBeDisabled();
    expect(screen.getByText("Save your changes before approving.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Save changes" }));
    await waitFor(() =>
      expect(api.saveFeedback).toHaveBeenCalledWith(
        7,
        expect.arrayContaining([expect.stringContaining("Git:")]),
        [expect.stringContaining("Python:"), "SQL: we would have liked to see more evidence of designing schemas."]
      )
    );
  });

  it("approves the draft and says it is shown", async () => {
    api_feedback(draft());
    vi.spyOn(api, "approveFeedback").mockResolvedValue(draft({ status: "approved" }));
    const user = userEvent.setup();
    render(<FeedbackPanel applicationId={7} />);
    await user.click(await screen.findByRole("button", { name: "Approve and show to the candidate" }));
    await waitFor(() => expect(api.approveFeedback).toHaveBeenCalledWith(7));
  });

  it("shows an approved feedback as approved", async () => {
    api_feedback(draft({ status: "approved" }));
    render(<FeedbackPanel applicationId={7} />);
    expect(await screen.findByRole("button", { name: "Approved and shown to the candidate" })).toBeDisabled();
  });

  it("shows the server's refusal of an edit", async () => {
    api_feedback(draft());
    vi.spyOn(api, "saveFeedback").mockRejectedValue(new Error("This feedback cannot be shown to a candidate: mentions a score, level or rank"));
    const user = userEvent.setup();
    render(<FeedbackPanel applicationId={7} />);
    const box = await screen.findByLabelText("Strength: Git");
    await user.type(box, " You scored 3.");
    await user.click(screen.getByRole("button", { name: "Save changes" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("mentions a score");
  });
});

function api_feedback(feedback) {
  vi.spyOn(api, "feedback").mockResolvedValue({ feedback, can_prepare: true });
}

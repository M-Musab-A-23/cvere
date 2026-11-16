import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../../../../../api.js";
import { FeedbackPanel } from "./FeedbackPanel";
import { OfferPanel } from "./OfferPanel";
import { renderWithApp } from "./testUtils";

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
const mockOffer = (offer: unknown, canSend = false) =>
  vi.spyOn(api, "offer").mockResolvedValue({ offer, can_send: canSend, defaults: DEFAULTS } as never);

describe("OfferPanel", () => {
  beforeEach(() => {
    mockOffer(null, true);
    vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:preview");
  });

  it("previews the letter before it can be sent, then sends it and gives a copyable message", async () => {
    vi.spyOn(api, "previewOffer").mockResolvedValue("blob:preview");
    vi.spyOn(api, "sendOffer").mockResolvedValue({
      offer: sentOffer(),
      link: "http://localhost:5173/status/abc",
      message: "Hello,\n\nWe would like to offer you the position.\nhttp://localhost:5173/status/abc",
    } as never);
    const user = userEvent.setup();
    renderWithApp(<OfferPanel applicationId="7" />);
    const form = await screen.findByRole("form", { name: "Offer details" });
    const send = within(form).getByRole("button", { name: "Send the offer" });
    expect(send).toBeDisabled();
    await user.type(within(form).getByLabelText(/Start date/), "2026-12-20");
    expect(send).toBeDisabled();
    expect(within(form).getByLabelText(/Employment type/)).toHaveValue("full time");
    await user.type(within(form).getByLabelText(/Compensation/), "PKR 400,000 per month");
    await user.click(within(form).getByRole("button", { name: "Preview the letter" }));
    await waitFor(() =>
      expect(api.previewOffer).toHaveBeenCalledWith("7", {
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
    expect((message as HTMLTextAreaElement).value).toContain("http://localhost:5173/status/abc");
    expect(screen.getByText(/Nothing is emailed/)).toBeInTheDocument();
    expect(await screen.findByText("The offer was sent")).toBeInTheDocument();
  });

  it("shows the server's refusal of the details", async () => {
    vi.spyOn(api, "previewOffer").mockRejectedValue(new Error("The start date cannot be in the past"));
    const user = userEvent.setup();
    renderWithApp(<OfferPanel applicationId="7" />);
    await user.type(await screen.findByLabelText(/Start date/), "2020-01-01");
    await user.click(screen.getByRole("button", { name: "Preview the letter" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("in the past");
  });

  it("shows a sent offer, and withdraws it only with a reason in a dialog", async () => {
    mockOffer(sentOffer());
    vi.spyOn(api, "withdrawOffer").mockResolvedValue({} as never);
    const user = userEvent.setup();
    renderWithApp(<OfferPanel applicationId="7" />);
    expect(await screen.findByText("Sent")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Open the letter/ })).toHaveAttribute("href", "/api/offers/4/letter");
    await user.click(screen.getByRole("button", { name: "Withdraw the offer" }));
    const dialog = await screen.findByRole("dialog", { name: "Withdraw the offer" });
    const confirm = within(dialog).getByRole("button", { name: "Withdraw" });
    expect(confirm).toBeDisabled();
    await user.click(within(dialog).getByLabelText(/Reason for withdrawing/));
    await user.paste("The budget for the role was cut.");
    await waitFor(() => expect(confirm).toBeEnabled());
    await user.click(confirm);
    await waitFor(() => expect(api.withdrawOffer).toHaveBeenCalledWith(4, "The budget for the role was cut."));
    expect(await screen.findByText("The offer was withdrawn")).toBeInTheDocument();
  });

  it.each([
    ["accepted", "Accepted", /accepted the offer/],
    ["declined", "Declined", /Reason given: Compensation/],
    ["withdrawn", "Withdrawn", /Withdrawn by Ada: Budget cut/],
    ["expired", "Expired", /deadline passed/],
  ])("shows a %s offer with its badge and no withdraw action", async (status, label, text) => {
    mockOffer(sentOffer({ status, decline_reason: "Compensation", withdrawn_by: "Ada", withdraw_reason: "Budget cut" }));
    renderWithApp(<OfferPanel applicationId="7" />);
    const badge = await screen.findByText(label);
    expect(badge.className).not.toMatch(/danger/);
    expect(screen.getByText(text)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Withdraw the offer" })).not.toBeInTheDocument();
  });

  it("says when there is no offer to send", async () => {
    mockOffer(null, false);
    renderWithApp(<OfferPanel applicationId="7" />);
    expect(await screen.findByText("There is no offer to send.")).toBeInTheDocument();
  });

  it("reports where the offer stands to the tab", async () => {
    mockOffer(sentOffer());
    const onStatus = vi.fn();
    renderWithApp(<OfferPanel applicationId="7" onStatus={onStatus} />);
    await waitFor(() => expect(onStatus).toHaveBeenCalledWith("sent"));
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
  const mockFeedback = (feedback: unknown) => vi.spyOn(api, "feedback").mockResolvedValue({ feedback, can_prepare: true } as never);

  it("offers to prepare feedback and shows nothing to the candidate until then", async () => {
    mockFeedback(null);
    vi.spyOn(api, "prepareFeedback").mockResolvedValue(draft() as never);
    const user = userEvent.setup();
    renderWithApp(<FeedbackPanel applicationId="7" />);
    expect(await screen.findByText(/Nothing is shown to the candidate until you prepare/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Prepare feedback" }));
    await waitFor(() => expect(api.prepareFeedback).toHaveBeenCalledWith("7"));
  });

  it("edits, saves and approves; approving needs saved changes", async () => {
    mockFeedback(draft());
    vi.spyOn(api, "saveFeedback").mockResolvedValue(draft() as never);
    const user = userEvent.setup();
    renderWithApp(<FeedbackPanel applicationId="7" />);
    const approve = await screen.findByRole("button", { name: "Approve and show to the candidate" });
    expect(approve).toBeEnabled();
    const box = screen.getByLabelText("Development area: SQL");
    await user.clear(box);
    await user.click(box);
    await user.paste("SQL: we would have liked to see more evidence of designing schemas.");
    await waitFor(() => expect(approve).toBeDisabled());
    expect(screen.getByText("Save your changes before approving.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Save changes" }));
    await waitFor(() =>
      expect(api.saveFeedback).toHaveBeenCalledWith(
        "7",
        expect.arrayContaining([expect.stringContaining("Git:")]),
        [expect.stringContaining("Python:"), "SQL: we would have liked to see more evidence of designing schemas."]
      )
    );
    expect(await screen.findByText("Feedback saved")).toBeInTheDocument();
  });

  it("approves the draft and says it is shown", async () => {
    mockFeedback(draft());
    vi.spyOn(api, "approveFeedback").mockResolvedValue(draft({ status: "approved" }) as never);
    const user = userEvent.setup();
    renderWithApp(<FeedbackPanel applicationId="7" />);
    await user.click(await screen.findByRole("button", { name: "Approve and show to the candidate" }));
    await waitFor(() => expect(api.approveFeedback).toHaveBeenCalledWith("7"));
    expect(await screen.findByText("Feedback approved and shown to the candidate")).toBeInTheDocument();
  });

  it("shows an approved feedback as approved", async () => {
    mockFeedback(draft({ status: "approved" }));
    renderWithApp(<FeedbackPanel applicationId="7" />);
    expect(await screen.findByRole("button", { name: "Approved and shown to the candidate" })).toBeDisabled();
  });

  it("shows the server's refusal of an edit", async () => {
    mockFeedback(draft());
    vi.spyOn(api, "saveFeedback").mockRejectedValue(new Error("This feedback cannot be shown to a candidate: mentions a score, level or rank"));
    const user = userEvent.setup();
    renderWithApp(<FeedbackPanel applicationId="7" />);
    const box = await screen.findByLabelText("Strength: Git");
    await user.click(box);
    await user.paste(" You scored 3.");
    await user.click(screen.getByRole("button", { name: "Save changes" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("mentions a score");
  });
});

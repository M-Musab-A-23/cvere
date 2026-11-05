import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../../api.js";
import StatusPage from "./StatusPage.jsx";

const OFFER = {
  status: "sent",
  job_title: "Backend engineer",
  start_date: "2026-12-20",
  employment_type: "full time",
  location: "Islamabad",
  compensation_text: "PKR 400,000 per month",
  response_deadline: "2026-11-27T09:00:00",
  responded_at: null,
  can_respond: true,
  letter_url: "/api/public/applications/status/tok/offer/letter",
  decline_reasons: ["Accepted another offer", "Compensation", "Prefer not to say"],
};

function status(extra = {}) {
  return {
    job_title: "Backend engineer",
    submitted_at: "2026-11-01T09:00:00",
    stage_label: "Received",
    interviews: [],
    offer: null,
    feedback: null,
    review: { can_request: false, max_message: 1000, status: null },
    ...extra,
  };
}

function renderPage() {
  return render(
    <MemoryRouter initialEntries={["/status/tok"]}>
      <Routes>
        <Route path="/status/:token" element={<StatusPage />} />
      </Routes>
    </MemoryRouter>
  );
}

beforeEach(() => {
  vi.spyOn(api, "demographics").mockResolvedValue({
    answers: null,
    submitted_at: null,
    editable: true,
    options: {},
  });
});
afterEach(() => vi.restoreAllMocks());

describe("the progress indicator", () => {
  it("has a final step, lit once an offer is answered", async () => {
    vi.spyOn(api, "applicationStatus").mockResolvedValue(status({ stage_label: "Offer accepted", offer: { ...OFFER, status: "accepted", can_respond: false } }));
    renderPage();
    const steps = within(await screen.findByRole("list", { name: "Progress" })).getAllByRole("listitem");
    expect(steps.map((s) => s.textContent)).toEqual(["Received", "Under review", "Interview", "Decision", "Outcome"]);
    expect(steps[4]).toHaveAttribute("aria-current", "step");
    expect(steps.every((s) => s.className.includes("done"))).toBe(true);
  });

  it("stops at Decision for a candidate who was not selected", async () => {
    vi.spyOn(api, "applicationStatus").mockResolvedValue(status({ stage_label: "Decision made" }));
    renderPage();
    const steps = within(await screen.findByRole("list", { name: "Progress" })).getAllByRole("listitem");
    expect(steps[3]).toHaveAttribute("aria-current", "step");
    expect(steps[4].className).not.toContain("done");
  });

  it("describes the right to a review as the app offers it", async () => {
    vi.spyOn(api, "applicationStatus").mockResolvedValue(status());
    renderPage();
    expect(await screen.findByText(/Once a decision has been made, you can ask for a person to review it/)).toBeInTheDocument();
  });
});

describe("the offer", () => {
  it("shows the terms, the letter and accept and decline buttons", async () => {
    vi.spyOn(api, "applicationStatus").mockResolvedValue(status({ stage_label: "Offer made", offer: OFFER }));
    renderPage();
    const card = await screen.findByRole("region", { name: "Your offer" });
    expect(within(card).getByText("PKR 400,000 per month")).toBeInTheDocument();
    expect(within(card).getByText("Islamabad")).toBeInTheDocument();
    expect(within(card).getByRole("link", { name: /Download your offer letter/ })).toHaveAttribute(
      "href",
      "/api/public/applications/status/tok/offer/letter"
    );
    expect(within(card).getByRole("button", { name: "Accept the offer" })).toBeInTheDocument();
    expect(within(card).getByRole("button", { name: "Decline the offer" })).toBeInTheDocument();
  });

  it("asks for confirmation before accepting, and sends nothing until it is given", async () => {
    vi.spyOn(api, "applicationStatus").mockResolvedValue(status({ stage_label: "Offer made", offer: OFFER }));
    vi.spyOn(api, "acceptOffer").mockResolvedValue({});
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: "Accept the offer" }));
    expect(api.acceptOffer).not.toHaveBeenCalled();
    const confirm = screen.getByRole("group", { name: "Confirm acceptance" });
    await user.click(within(confirm).getByRole("button", { name: "Go back" }));
    expect(screen.queryByRole("group", { name: "Confirm acceptance" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Accept the offer" }));
    await user.click(screen.getByRole("button", { name: "Yes, accept" }));
    await waitFor(() => expect(api.acceptOffer).toHaveBeenCalledWith("tok"));
    expect(api.applicationStatus).toHaveBeenCalledTimes(2); // reloaded
  });

  it("declines with an optional reason from the list, after a confirmation", async () => {
    vi.spyOn(api, "applicationStatus").mockResolvedValue(status({ stage_label: "Offer made", offer: OFFER }));
    vi.spyOn(api, "declineOffer").mockResolvedValue({});
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: "Decline the offer" }));
    expect(api.declineOffer).not.toHaveBeenCalled();
    await user.selectOptions(screen.getByLabelText(/Reason \(optional\)/), "Compensation");
    await user.click(screen.getByRole("button", { name: "Yes, decline" }));
    await waitFor(() => expect(api.declineOffer).toHaveBeenCalledWith("tok", "Compensation"));
  });

  it("declines without a reason too", async () => {
    vi.spyOn(api, "applicationStatus").mockResolvedValue(status({ stage_label: "Offer made", offer: OFFER }));
    vi.spyOn(api, "declineOffer").mockResolvedValue({});
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: "Decline the offer" }));
    await user.click(screen.getByRole("button", { name: "Yes, decline" }));
    await waitFor(() => expect(api.declineOffer).toHaveBeenCalledWith("tok", ""));
  });

  it("shows an expired offer without buttons or a letter", async () => {
    vi.spyOn(api, "applicationStatus").mockResolvedValue(
      status({ stage_label: "Under review", offer: { ...OFFER, status: "expired", can_respond: false, letter_url: null } })
    );
    renderPage();
    expect(await screen.findByText(/expired because it was not answered/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Accept the offer" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Download/ })).not.toBeInTheDocument();
  });

  it("says the details are coming when the offer has not been sent yet", async () => {
    vi.spyOn(api, "applicationStatus").mockResolvedValue(status({ stage_label: "Offer made" }));
    renderPage();
    expect(await screen.findByText(/details of your offer will appear here shortly/)).toBeInTheDocument();
  });

  it("shows an answered offer", async () => {
    vi.spyOn(api, "applicationStatus").mockResolvedValue(
      status({ stage_label: "Offer accepted", offer: { ...OFFER, status: "accepted", can_respond: false, responded_at: "2026-11-21T10:00:00" } })
    );
    renderPage();
    expect(await screen.findByText(/You accepted this offer on/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Accept the offer" })).not.toBeInTheDocument();
  });
});

describe("feedback", () => {
  it("shows approved feedback under its own heading, and nothing when there is none", async () => {
    vi.spyOn(api, "applicationStatus").mockResolvedValueOnce(status({ stage_label: "Decision made" }));
    const { unmount } = renderPage();
    await screen.findByText("Decision made", { selector: "strong" });
    expect(screen.queryByText("Feedback on your application")).not.toBeInTheDocument();
    unmount();

    vi.spyOn(api, "applicationStatus").mockResolvedValue(
      status({
        stage_label: "Decision made",
        feedback: {
          strengths: ["Git: your application and interviews showed relevant evidence."],
          development: ["Python: we would have liked to see more evidence of a deployed Python service with tests."],
        },
      })
    );
    renderPage();
    const card = await screen.findByRole("region", { name: "Feedback on your application" });
    expect(within(card).getByText(/Git: your application/)).toBeInTheDocument();
    expect(within(card).getByText(/more evidence of a deployed Python service/)).toBeInTheDocument();
  });
});

describe("the human review", () => {
  const decided = (review) => status({ stage_label: "Decision made", review: { max_message: 1000, ...review } });

  it("is offered after a decision, with an optional message of up to 1000 characters", async () => {
    vi.spyOn(api, "applicationStatus").mockResolvedValue(decided({ can_request: true, status: null }));
    vi.spyOn(api, "requestReview").mockResolvedValue({});
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: "Ask for a human review of this decision" }));
    const box = screen.getByLabelText(/Anything you would like the reviewer to know/);
    expect(box).toHaveAttribute("maxlength", "1000");
    await user.type(box, "Please look at my project.");
    expect(screen.getByText("26 of 1000 characters")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Send my request" }));
    await waitFor(() => expect(api.requestReview).toHaveBeenCalledWith("tok", "Please look at my project."));
  });

  it("can be sent without a message", async () => {
    vi.spyOn(api, "applicationStatus").mockResolvedValue(decided({ can_request: true, status: null }));
    vi.spyOn(api, "requestReview").mockResolvedValue({});
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: "Ask for a human review of this decision" }));
    await user.click(screen.getByRole("button", { name: "Send my request" }));
    await waitFor(() => expect(api.requestReview).toHaveBeenCalledWith("tok", ""));
  });

  it("is not offered when there is no decision, and not again once asked", async () => {
    vi.spyOn(api, "applicationStatus").mockResolvedValueOnce(status());
    const { unmount } = renderPage();
    await screen.findByText("Application status");
    expect(screen.queryByText("Human review")).not.toBeInTheDocument();
    unmount();

    vi.spyOn(api, "applicationStatus").mockResolvedValue(decided({ can_request: false, status: "open", requested_at: "2026-11-12T08:00:00" }));
    renderPage();
    expect(await screen.findByText(/We received your request on/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Ask for a human review/ })).not.toBeInTheDocument();
  });

  it("shows the answer once it is resolved", async () => {
    vi.spyOn(api, "applicationStatus").mockResolvedValue(
      decided({ can_request: false, status: "resolved", outcome: "upheld", response: "A second person re-read the interviews and agrees." })
    );
    renderPage();
    expect(await screen.findByText("A second person re-read the interviews and agrees.")).toBeInTheDocument();
    expect(screen.getByText(/The decision stands/)).toBeInTheDocument();
  });

  it("shows a refusal", async () => {
    vi.spyOn(api, "applicationStatus").mockResolvedValue(decided({ can_request: true, status: null }));
    vi.spyOn(api, "requestReview").mockRejectedValue(new Error("A review of this application has already been requested"));
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: "Ask for a human review of this decision" }));
    await user.click(screen.getByRole("button", { name: "Send my request" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("already been requested");
  });
});

describe("the self-identification section", () => {
  it("is on the status page", async () => {
    vi.spyOn(api, "applicationStatus").mockResolvedValue(status());
    renderPage();
    expect(await screen.findByRole("region", { name: "Help us check our process is fair" })).toBeInTheDocument();
  });
});

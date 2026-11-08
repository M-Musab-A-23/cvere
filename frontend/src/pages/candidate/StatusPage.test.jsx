import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../../api.js";
import StatusPage from "./StatusPage";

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

const RETENTION = {
  retention_days: 180,
  removal_date: null,
  text: "We keep your personal details and your CV until 180 days after this job closes, and then remove them.",
  can_export: true,
  can_delete: true,
  delete_effect: "withdraw",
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
    retention: RETENTION,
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
  const names = (steps) => steps.map((s) => s.textContent.replace(/^\d/, "").replace(" (done)", ""));

  it("has a final step, shown once there is an offer and current once it is answered", async () => {
    vi.spyOn(api, "applicationStatus").mockResolvedValue(status({ stage_label: "Offer accepted", offer: { ...OFFER, status: "accepted", can_respond: false } }));
    renderPage();
    const steps = within(await screen.findByRole("list", { name: "Progress" })).getAllByRole("listitem");
    expect(names(steps)).toEqual(["Received", "Under review", "Interview", "Decision", "Outcome"]);
    expect(steps[4]).toHaveAttribute("aria-current", "step");
    expect(steps.slice(0, 4).every((s) => s.dataset.state === "done")).toBe(true);
  });

  it("stops at Decision for a candidate who was not selected", async () => {
    vi.spyOn(api, "applicationStatus").mockResolvedValue(status({ stage_label: "Decision made" }));
    renderPage();
    const steps = within(await screen.findByRole("list", { name: "Progress" })).getAllByRole("listitem");
    expect(names(steps)).toEqual(["Received", "Under review", "Interview", "Decision"]);
    expect(steps[3]).toHaveAttribute("aria-current", "step");
    expect(steps.slice(0, 3).every((s) => s.dataset.state === "done")).toBe(true);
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
    await screen.findByRole("heading", { level: 1, name: "Backend engineer" });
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

describe("your data", () => {
  it("states the retention period in plain language", async () => {
    vi.spyOn(api, "applicationStatus").mockResolvedValue(status());
    renderPage();
    const card = await screen.findByRole("region", { name: "Your data" });
    expect(within(card).getByText(/until 180 days after this job closes, and then remove them/)).toBeInTheDocument();
  });

  it("downloads a copy of the data only after a confirmation that says what is left out", async () => {
    vi.spyOn(api, "applicationStatus").mockResolvedValue(status());
    vi.spyOn(api, "exportMyData").mockResolvedValue({ reference: "CV-000001", submitted: {} });
    const user = userEvent.setup();
    renderPage();
    const card = await screen.findByRole("region", { name: "Your data" });
    await user.click(within(card).getByRole("button", { name: "Download my data" }));
    expect(api.exportMyData).not.toHaveBeenCalled();
    const confirm = screen.getByRole("group", { name: "Confirm download" });
    expect(confirm).toHaveTextContent(/internal notes, other candidates, or the names and scores of interviewers/);
    await user.click(within(confirm).getByRole("button", { name: "Go back" }));
    expect(screen.queryByRole("group", { name: "Confirm download" })).not.toBeInTheDocument();
    await user.click(within(card).getByRole("button", { name: "Download my data" }));
    await user.click(screen.getByRole("button", { name: "Yes, download" }));
    await waitFor(() => expect(api.exportMyData).toHaveBeenCalledWith("tok"));
    expect(await screen.findByText(/A copy of your data has been downloaded/)).toBeInTheDocument();
  });

  it("before a decision, says that deleting withdraws the application, and needs the box ticked", async () => {
    vi.spyOn(api, "applicationStatus").mockResolvedValue(status());
    vi.spyOn(api, "deleteMyApplication").mockResolvedValue({
      outcome: "withdrawn",
      message: "Your application has been withdrawn and your personal data removed.",
    });
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: "Delete my application" }));
    const confirm = screen.getByRole("group", { name: "Confirm deletion" });
    expect(confirm).toHaveTextContent(/withdraws your application/);
    expect(confirm).toHaveTextContent(/cannot be undone/);
    const yes = within(confirm).getByRole("button", { name: "Yes, delete my application" });
    expect(yes).toBeDisabled();
    await user.click(within(confirm).getByLabelText("I understand that this cannot be undone"));
    await user.click(yes);
    await waitFor(() => expect(api.deleteMyApplication).toHaveBeenCalledWith("tok"));
    const done = await screen.findByRole("region", { name: "Application deleted" });
    expect(done).toHaveTextContent("Your application has been withdrawn and your personal data removed.");
    expect(screen.queryByRole("region", { name: "Your data" })).not.toBeInTheDocument();
  });

  it("after a decision, says the decision is kept without the candidate's details", async () => {
    vi.spyOn(api, "applicationStatus").mockResolvedValue(
      status({ stage_label: "Decision made", retention: { ...RETENTION, delete_effect: "anonymise" } })
    );
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: "Delete my application" }));
    const confirm = screen.getByRole("group", { name: "Confirm deletion" });
    expect(confirm).toHaveTextContent(/The decision on your application is kept without your details/);
    expect(confirm).not.toHaveTextContent(/withdraws/);
  });

  it("shows a refusal and keeps the page", async () => {
    vi.spyOn(api, "applicationStatus").mockResolvedValue(status());
    vi.spyOn(api, "deleteMyApplication").mockRejectedValue(new Error("This application has already been deleted"));
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: "Delete my application" }));
    await user.click(screen.getByLabelText("I understand that this cannot be undone"));
    await user.click(screen.getByRole("button", { name: "Yes, delete my application" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("already been deleted");
    expect(screen.getByRole("region", { name: "Your data" })).toBeInTheDocument();
  });

  it("offers no delete button to a hired candidate", async () => {
    vi.spyOn(api, "applicationStatus").mockResolvedValue(
      status({
        stage_label: "Offer accepted",
        retention: {
          ...RETENTION,
          can_delete: false,
          delete_effect: null,
          text: "Because you accepted an offer, your application is kept with your employment records until an administrator archives it.",
        },
      })
    );
    renderPage();
    const card = await screen.findByRole("region", { name: "Your data" });
    expect(within(card).getByText(/kept with your employment records/)).toBeInTheDocument();
    expect(within(card).queryByRole("button", { name: "Delete my application" })).not.toBeInTheDocument();
    expect(within(card).getByRole("button", { name: "Download my data" })).toBeInTheDocument();
  });
});

// Decision: an admin proposes an offer and cannot approve it; another admin approves it; the
// offer is sent and the candidate accepts. The other candidate is rejected with feedback, asks for
// a human review, and a recruiter resolves it.
import { expect, test } from "@playwright/test";
import { apiPost, checkA11y, login, needState, USERS } from "./support/helpers.js";

test.describe.configure({ mode: "serial" });

function dayAhead(days) {
  const date = new Date(Date.now() + days * 24 * 3600 * 1000);
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Karachi" }).format(date);
}

async function openDecisionTab(page, applicationId) {
  await page.goto(`/recruiter/applications/${applicationId}`);
  await page.getByRole("tab", { name: "Decision" }).click();
  await expect(page.getByRole("heading", { name: "Decision packet" })).toBeVisible();
}

test("an admin proposes an offer and cannot approve it", async ({ page }, testInfo) => {
  const { strongId } = needState("strongId");
  await login(page, "admin");
  await openDecisionTab(page, strongId);
  await checkA11y(page, testInfo, "decision-tab");

  const form = page.getByRole("form", { name: "Decision" });
  await form.getByRole("radio", { name: "Make an offer" }).check();
  await expect(form.getByText("An offer needs the approval of an admin other than you")).toBeVisible();
  await form.getByLabel(/Reason/).fill("Both interviewers recommend her and the CV evidence is strong.");
  await form.getByRole("button", { name: "Propose the offer" }).click();
  await expect(
    page.getByText(`The offer is waiting for approval by an admin other than ${USERS.admin.name}.`)
  ).toBeVisible();

  await page.goto("/recruiter/approvals");
  const offer = page.getByRole("article", { name: /^Offer for / });
  await expect(offer).toBeVisible();
  await expect(offer.getByText("You proposed this offer, so another admin has to approve it.")).toBeVisible();
  await expect(offer.getByRole("button", { name: "Approve the offer" })).toHaveCount(0);

  // The server refuses too, whatever the page shows.
  const pending = await (await page.request.get("/api/decisions/pending")).json();
  const refused = await apiPost(page, `/decisions/${pending[0].id}/approve`, { note: "" });
  expect(refused.status()).toBeGreaterThanOrEqual(400);
  expect(refused.status()).toBeLessThan(500);
});

test("another admin approves, and the offer is sent", async ({ page }, testInfo) => {
  const { strongId } = needState("strongId");
  await login(page, "approver");
  await page.goto("/recruiter/approvals");
  const offer = page.getByRole("article", { name: /^Offer for / });
  await expect(offer).toContainText(`proposed by ${USERS.admin.name}`);
  await checkA11y(page, testInfo, "approvals");
  await offer.getByRole("button", { name: "Approve the offer" }).click();
  await expect(page.getByText("No offers are waiting")).toBeVisible();

  await openDecisionTab(page, strongId);
  const details = page.getByRole("form", { name: "Offer details" });
  await details.getByLabel(/Start date/).fill(dayAhead(30));
  await details.getByLabel(/Compensation/).fill("PKR 400,000 a month");
  await details.getByRole("button", { name: "Preview the letter" }).click();
  await details.getByRole("button", { name: "Send the offer" }).click();
  await expect(page.getByLabel("Message to the candidate")).toHaveValue(/\/status\//);
});

test("the candidate accepts the offer", async ({ page }, testInfo) => {
  const { strongToken } = needState("strongToken");
  await page.goto(`/status/${strongToken}`);
  const offer = page.getByRole("region", { name: "Your offer" });
  await expect(offer).toContainText("PKR 400,000 a month");
  await checkA11y(page, testInfo, "status-with-offer");
  await offer.getByRole("button", { name: "Accept the offer" }).click();
  await offer.getByRole("button", { name: "Yes, accept" }).click();
  await expect(offer.getByText(/You accepted this offer/)).toBeVisible();
  await expect(page.getByText("Offer accepted")).toBeVisible();
});

test("a recruiter rejects the other candidate and approves feedback", async ({ page }) => {
  const { weakId } = needState("weakId");
  await login(page, "recruiter");
  await openDecisionTab(page, weakId);
  const form = page.getByRole("form", { name: "Decision" });
  await form.getByRole("radio", { name: "Reject" }).check();
  await form.getByLabel(/Reason/).fill("The panel found too little API experience for this role.");
  await form.getByRole("button", { name: "Reject the candidate" }).click();

  const feedback = page.getByRole("region", { name: "Feedback for the candidate" });
  await feedback.getByRole("button", { name: "Prepare feedback" }).click();
  await expect(feedback.getByRole("group", { name: "Strengths" })).toBeVisible();
  await feedback.getByRole("button", { name: "Approve and show to the candidate" }).click();
  await expect(feedback.getByRole("button", { name: "Approved and shown to the candidate" })).toBeDisabled();
});

test("the rejected candidate reads the feedback and asks for a human review", async ({ page }) => {
  const { weakToken } = needState("weakToken");
  await page.goto(`/status/${weakToken}`);
  await expect(page.getByRole("region", { name: "Feedback on your application" })).toBeVisible();
  const review = page.getByRole("region", { name: "Human review" });
  await review.getByRole("button", { name: "Ask for a human review of this decision" }).click();
  await review.getByLabel(/Anything you would like the reviewer to know/).fill(
    "I have built more APIs since the course; could someone look again?"
  );
  await review.getByRole("button", { name: "Send my request" }).click();
  await expect(review.getByText(/We received your request/)).toBeVisible();
});

test("a recruiter resolves the review request", async ({ page }, testInfo) => {
  const { weakToken } = needState("weakToken");
  await login(page, "recruiter");
  await page.goto("/recruiter/reviews");
  const request = page.getByRole("article", { name: /^Review request for / });
  await expect(request).toContainText("I have built more APIs since the course");
  await checkA11y(page, testInfo, "review-requests");
  await request.getByRole("radio", { name: /Upheld/ }).check();
  await request.getByLabel(/Response to the candidate/).fill(
    "A second recruiter read the scorecards again and the decision stands. Thank you for asking."
  );
  await request.getByRole("button", { name: "Resolve the request" }).click();
  await expect(page.getByText("No review requests")).toBeVisible();

  await page.goto(`/status/${weakToken}`);
  const review = page.getByRole("region", { name: "Human review" });
  await expect(review).toContainText("The decision stands.");
  await expect(review).toContainText("A second recruiter read the scorecards again");
});

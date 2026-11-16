// Interviews: define a stage, assign interviewers, invite both candidates, the candidates book a
// slot on their status pages, both interviewers submit scorecards (each blind to the other's until
// their own is in), and the candidate's Interviews tab flags the disagreement.
import { expect, test } from "@playwright/test";
import { checkA11y, login, needState, saveState, USERS } from "./support/helpers.js";

test.describe.configure({ mode: "serial" });

const STAGE = "Technical";

// A date some days ahead in Asia/Karachi (the default zone of the availability form), YYYY-MM-DD.
function dayAhead(days) {
  const date = new Date(Date.now() + days * 24 * 3600 * 1000);
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Karachi" }).format(date);
}

test("recruiter assigns interviewers and defines a stage", async ({ page }, testInfo) => {
  const { jobId } = needState("jobId");
  await login(page, "recruiter");
  await page.goto(`/app/jobs/${jobId}?tab=interviews`);
  const interviewers = page.getByRole("region", { name: "Interviewers" });
  for (const who of ["interviewer1", "interviewer2"]) {
    await interviewers.getByLabel("Interviewer to assign").selectOption({ label: USERS[who].name });
    await interviewers.getByRole("button", { name: "Assign" }).click();
    await expect(interviewers.getByRole("button", { name: `Remove ${USERS[who].name}` })).toBeVisible();
  }

  const plan = page.getByRole("region", { name: "Interview plan" });
  await plan.getByRole("button", { name: "Add stage" }).click();
  const editor = page.getByRole("form", { name: "Interview stage" });
  await editor.getByLabel(/Stage name/).fill(STAGE);
  await editor.getByLabel(/Duration/).fill("45");
  // Dimensions with interview evidence are chosen to start with.
  await expect(editor.getByRole("checkbox", { name: /API development/ })).toBeChecked();
  await expect(editor.getByRole("checkbox", { name: /Communication/ })).toBeChecked();
  for (const who of ["interviewer1", "interviewer2"]) {
    await editor.getByRole("checkbox", { name: USERS[who].name }).check();
  }
  await checkA11y(page, testInfo, "job-interviews-tab");
  await editor.getByRole("button", { name: "Save stage" }).click();
  await expect(plan.getByRole("heading", { name: new RegExp(STAGE) })).toBeVisible();
});

test("recruiter invites both candidates and gets the invitation message", async ({ page }) => {
  const { strongId, weakId } = needState("strongId", "weakId");
  await login(page, "recruiter");
  for (const id of [strongId, weakId]) {
    await page.goto(`/app/candidates/${id}`);
    await page.getByRole("tab", { name: "Interviews" }).click();
    await page.getByRole("button", { name: "Invite to this stage" }).click();
    const message = page.getByLabel("Invitation message");
    await expect(message).toBeVisible();
    await expect(message).toHaveValue(/\/status\//);
  }
});

test("an interviewer publishes availability", async ({ page }) => {
  await login(page, "interviewer1");
  await page.goto("/app/interviews");
  const form = page.getByRole("form", { name: "Publish availability" });
  await form.getByRole("textbox", { name: /^Date/ }).fill(dayAhead(3));
  await form.getByRole("textbox", { name: /^From/ }).fill("10:00");
  await form.getByRole("textbox", { name: /^To/ }).fill("11:30");
  await form.getByLabel(/Cut this window/).check();
  await form.getByRole("button", { name: "Publish" }).click();
  await expect(page.getByRole("status").filter({ hasText: "2 slots published" })).toBeVisible();
});

test("both candidates book a slot on their status page", async ({ page }) => {
  const { strongToken, weakToken } = needState("strongToken", "weakToken");
  for (const token of [strongToken, weakToken]) {
    await page.goto(`/status/${token}`);
    const book = page.getByRole("region", { name: "Book your interview" });
    await expect(book.getByRole("heading", { name: new RegExp(STAGE) })).toBeVisible();
    const slots = book.getByRole("radio");
    await expect(slots.first()).toBeVisible();
    await slots.first().check();
    await book.getByRole("button", { name: "Book this time" }).click();
    await expect(page.getByText("Your interview is booked.")).toBeVisible();
    await expect(page.getByRole("heading", { name: "Your interview" })).toBeVisible();
  }
});

test("recruiter sees the bookings", async ({ page }) => {
  const { strongId, weakId } = needState("strongId", "weakId");
  await login(page, "recruiter");
  const bookings = {};
  for (const [key, id] of [["strongBooking", strongId], ["weakBooking", weakId]]) {
    await page.goto(`/app/candidates/${id}?tab=interviews`);
    await page.getByRole("tab", { name: "Interviews" }).click();
    const link = page.getByRole("link", { name: "Open the interview page" });
    await expect(link).toBeVisible();
    bookings[key] = Number((await link.getAttribute("href")).split("/").pop());
  }
  saveState(bookings);
});

async function fillScorecard(page, levels, recommendation, summary) {
  const card = page.getByRole("form", { name: "Scorecard" });
  for (const [name, level] of Object.entries(levels)) {
    await card.getByRole("radio", { name: `${name} level ${level}`, exact: true }).check();
    await card.getByLabel(`Notes on ${name}`).fill(`Explained the ${name.toLowerCase()} work in detail.`);
  }
  await card.getByRole("radio", { name: recommendation, exact: true }).check();
  await card.getByLabel("Summary").fill(summary);
  await card.getByRole("button", { name: "Submit scorecard" }).click();
  await expect(card.getByText("Submitted and locked")).toBeVisible();
  await expect(card.getByText("Only an admin can unlock it.")).toBeVisible();
}

const SCORES = {
  strongBooking: [
    ["interviewer1", { "API development": 5, Communication: 4 }, "Strong yes"],
    ["interviewer2", { "API development": 2, Communication: 4 }, "Yes"],
  ],
  weakBooking: [
    ["interviewer1", { "API development": 2, Communication: 3 }, "No"],
    ["interviewer2", { "API development": 2, Communication: 2 }, "No"],
  ],
};

test("interviewers submit scorecards without seeing each other's first", async ({ browser }, testInfo) => {
  const state = needState("strongBooking", "weakBooking");
  for (const [bookingKey, panel] of Object.entries(SCORES)) {
    const bookingId = state[bookingKey];
    for (const [index, [who, levels, recommendation]] of panel.entries()) {
      const context = await browser.newContext();
      const page = await context.newPage();
      await login(page, who);
      await page.goto("/app/interviews");
      await page.locator(`a[href="/app/interviews/${bookingId}"]`).first().click();
      await expect(page.getByRole("heading", { name: "Your scorecard" })).toBeVisible();
      if (bookingKey === "strongBooking" && index === 0) await checkA11y(page, testInfo, "interview-page");

      // Before submitting, the others' scorecards are hidden, in the page and by the API.
      await expect(page.getByText("The other interviewers' scorecards stay hidden until you submit your own.")).toBeVisible();
      const early = await page.request.get(`/api/interview-bookings/${bookingId}/scorecards`);
      expect(early.status()).toBe(403);

      await fillScorecard(page, levels, recommendation, `${USERS[who].name}: summary of the interview.`);
      const others = page.getByRole("region", { name: "Submitted scorecards" });
      await expect(others).toBeVisible();
      if (index === 1) await expect(others).toContainText(USERS[panel[0][0]].name);
      await context.close();
    }
  }
});

test("the candidate's Interviews tab flags the disagreement", async ({ page }, testInfo) => {
  const { strongId, weakId } = needState("strongId", "weakId");
  await login(page, "recruiter");
  await page.goto(`/app/candidates/${strongId}`);
  await page.getByRole("tab", { name: "Interviews" }).click();
  const results = page.getByRole("region", { name: "Interview results" });
  const api = results.getByRole("row", { name: /API development/ });
  await expect(api).toContainText("Disagree");
  await expect(results.getByRole("row", { name: /Communication/ })).not.toContainText("Disagree");
  const warning = results.getByRole("note").filter({ hasText: "Interviewers disagree" });
  await expect(warning).toContainText("API development");
  await expect(page.getByRole("table", { name: "Interview stages for this candidate" })).toContainText("Booked");
  await checkA11y(page, testInfo, "candidate-interviews-tab");

  await page.goto(`/app/candidates/${weakId}`);
  await page.getByRole("tab", { name: "Interviews" }).click();
  await expect(page.getByRole("region", { name: "Interview results" })).not.toContainText("Interviewers disagree");
});

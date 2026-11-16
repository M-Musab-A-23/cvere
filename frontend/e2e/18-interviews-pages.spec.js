// Interview pages after 05 and 06: an interviewer's My interviews by day, an interview with its
// scorecard (the others hidden until one's own is submitted), availability with the overlap check,
// and a recruiter editing a stage; axe and no sideways scroll at 1440 and 390.
import { expect, test } from "@playwright/test";
import { checkA11y, expectNoSideScroll, login, needState } from "./support/helpers.js";

test.describe.configure({ mode: "serial" });

const STAGE = "Technical";

function dayAhead(days) {
  const date = new Date(Date.now() + days * 24 * 3600 * 1000);
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Karachi" }).format(date);
}

test("an interviewer sees their interviews by day with the scorecard status", async ({ page }) => {
  const { strongBooking } = needState("strongBooking");
  await login(page, "interviewer1");
  await page.goto("/app/interviews");
  await expect(page.getByRole("heading", { level: 1, name: "My interviews" })).toBeVisible();
  const link = page.locator(`a[href="/app/interviews/${strongBooking}"]`).first();
  await expect(link).toContainText(/CV-\d{6} · Technical/);
  const item = link.locator("xpath=ancestor::li[1]");
  await expect(item).toContainText("Scorecard submitted");
  // Each group of interviews is headed by its day.
  await expect(page.getByRole("region", { name: /\d{4}$/ }).first()).toBeVisible();
});

test("the interview page keeps the other scorecards hidden until one's own is submitted", async ({ page }) => {
  const { strongBooking } = needState("strongBooking");
  await login(page, "interviewer1");
  // The interviewer has submitted already (05), so the others are shown.
  await page.goto(`/app/interviews/${strongBooking}`);
  await expect(page.getByRole("region", { name: "Submitted scorecards" })).toBeVisible();
  await expect(page.getByText("Submitted and locked")).toBeVisible();

  // The same page before a submission: the answer is stood in for, with no scorecard of one's own.
  const asked = [];
  page.on("request", (request) => {
    if (request.url().includes(`/interview-bookings/${strongBooking}/scorecards`)) asked.push(request.url());
  });
  await page.route(new RegExp(`/api/interview-bookings/${strongBooking}$`), async (route) => {
    const response = await route.fetch();
    const body = await response.json();
    await route.fulfill({ response, json: { ...body, scorecard: null, others_visible: false } });
  });
  await page.reload();
  await expect(page.getByText("The other interviewers' scorecards stay hidden until you submit your own.")).toBeVisible();
  await expect(page.getByRole("region", { name: "Submitted scorecards" })).toHaveCount(0);
  const card = page.getByRole("form", { name: "Scorecard" });
  await expect(card.getByRole("button", { name: "Submit scorecard" })).toBeDisabled();
  await expect(card.getByText(/Still needed: /)).toBeVisible();
  expect(asked).toEqual([]);
  // The server refuses the others' scorecards too until one's own is in (05 checks the 403).
});

test("an interviewer publishes a slot, is stopped on an overlap, and removes it", async ({ page }) => {
  await login(page, "interviewer1");
  await page.goto("/app/interviews");
  const form = page.getByRole("form", { name: "Publish availability" });
  const date = dayAhead(9);
  await form.getByRole("textbox", { name: /^Date/ }).fill(date);
  await form.getByRole("textbox", { name: /^From/ }).fill("14:00");
  await form.getByRole("textbox", { name: /^To/ }).fill("15:00");
  await form.getByRole("button", { name: "Publish" }).click();
  await expect(page.getByRole("status").filter({ hasText: "1 slot published" })).toBeVisible();

  // The same time again overlaps the slot just published, and is refused before it is sent.
  await form.getByRole("textbox", { name: /^From/ }).fill("14:30");
  await form.getByRole("textbox", { name: /^To/ }).fill("15:30");
  await form.getByRole("button", { name: "Publish" }).click();
  await expect(form.getByRole("alert")).toContainText("overlaps a slot you have already published");

  // A time in the past is refused too.
  await form.getByRole("textbox", { name: /^Date/ }).fill(dayAhead(-2));
  await form.getByRole("button", { name: "Publish" }).click();
  await expect(form.getByRole("alert")).toContainText("already passed");

  const slots = page.getByRole("list", { name: "Upcoming slots" });
  const remove = slots.getByRole("button", { name: /^Remove the slot .*14:00/ });
  await remove.first().click();
  await expect(page.getByRole("status").filter({ hasText: "Slot removed" })).toBeVisible();
});

test("a recruiter edits a stage of the interview plan", async ({ page }) => {
  const { jobId } = needState("jobId");
  await login(page, "recruiter");
  await page.goto(`/app/jobs/${jobId}?tab=interviews`);
  const plan = page.getByRole("region", { name: "Interview plan" });
  await plan.getByRole("button", { name: `Edit ${STAGE}` }).click();
  const editor = page.getByRole("form", { name: "Interview stage" });
  await editor.getByLabel(/Duration/).fill("50");
  await editor.getByRole("button", { name: "Save stage" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Stage saved" })).toBeVisible();
  await expect(plan.getByRole("heading", { name: new RegExp(`${STAGE}.*50 min`) })).toBeVisible();
});

for (const [width, height] of [
  [1440, 900],
  [390, 844],
]) {
  test(`the interview pages have no accessibility violations and no sideways scroll at ${width}px`, async ({ page }, testInfo) => {
    const { strongBooking } = needState("strongBooking");
    await page.setViewportSize({ width, height });
    await login(page, "interviewer1");
    for (const [name, path] of [
      ["my-interviews", "/app/interviews"],
      ["interview", `/app/interviews/${strongBooking}`],
    ]) {
      await page.goto(path);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      await page.waitForLoadState("networkidle");
      await checkA11y(page, testInfo, `${name}-${width}`);
      await expectNoSideScroll(page, name);
    }
  });
}

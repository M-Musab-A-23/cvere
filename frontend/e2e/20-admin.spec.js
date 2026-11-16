// Admin pages: users (create, copy the one-time password, deactivate, reactivate), data retention
// with its confirmations, the activity log showing an identity reveal, and the fairness page's
// small-sample warning; axe and no sideways scroll at 1440 and 390.
import { expect, test } from "@playwright/test";
import { CANDIDATES, apiPost, checkA11y, expectNoSideScroll, login, makePdf, needState, saveState } from "./support/helpers.js";

test.describe.configure({ mode: "serial" });

const NEW_USER = { name: "Pat Panel", email: "pat.panel@example.com" };
const APPLICANT = {
  ...CANDIDATES.weak,
  email: "bilal.admin@example.com",
  cv: CANDIDATES.weak.cv.map((l) => l.replace("bilal.khan@", "bilal.admin@")),
};

test("an admin creates a user and copies the one-time password, shown once", async ({ page, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await login(page, "admin");
  await page.goto("/app/users");
  const form = page.getByRole("form", { name: "New user" });
  await form.getByRole("button", { name: "Create user" }).click();
  await expect(page.getByText("Enter the person's full name.")).toBeVisible();
  await form.getByLabel("Full name").fill(NEW_USER.name);
  await form.getByLabel("Email").fill(NEW_USER.email);
  await form.getByLabel("Role").selectOption("interviewer");
  await form.getByRole("button", { name: "Create user" }).click();
  const secret = page.getByTestId("one-time-password");
  await expect(secret).toBeVisible();
  await expect(page.getByText(/it will not be shown again/)).toBeVisible();
  const password = (await secret.textContent()).trim();
  await page.getByRole("button", { name: "Copy password" }).click();
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(password);
  await page.getByRole("button", { name: "I have copied it" }).click();
  await expect(secret).toHaveCount(0);
  await page.reload();
  await expect(page.getByTestId("one-time-password")).toHaveCount(0);
});

test("an admin deactivates and reactivates the user, each after a confirmation", async ({ page }) => {
  await login(page, "admin");
  await page.goto("/app/users");
  const row = page.getByRole("row").filter({ hasText: NEW_USER.email });
  await row.getByRole("button", { name: `Deactivate ${NEW_USER.name}` }).click();
  const off = page.getByRole("dialog", { name: "Deactivate this account" });
  await off.getByRole("button", { name: "Cancel" }).click();
  await expect(row).toContainText("Active");
  await row.getByRole("button", { name: `Deactivate ${NEW_USER.name}` }).click();
  await off.getByRole("button", { name: "Deactivate" }).click();
  await expect(row).toContainText("Deactivated");
  await row.getByRole("button", { name: `Reactivate ${NEW_USER.name}` }).click();
  await page.getByRole("dialog", { name: "Reactivate this account" }).getByRole("button", { name: "Reactivate" }).click();
  await expect(row).toContainText("Active");
});

test("data retention asks before a sweep and runs it on confirmation", async ({ page }) => {
  await login(page, "admin");
  await page.goto("/app/retention");
  await expect(page.getByRole("region", { name: "Policy" })).toBeVisible();
  await page.getByRole("button", { name: "Run now" }).click();
  const dialog = page.getByRole("dialog", { name: "Run the sweep now" });
  await expect(dialog).toContainText(/nothing will be removed|cannot be undone/);
  await dialog.getByRole("button", { name: "Go back" }).click();
  await expect(dialog).toHaveCount(0);
  await page.getByRole("button", { name: "Run now" }).click();
  await dialog.getByRole("button", { name: "Yes, run the sweep" }).click();
  await expect(page.getByRole("status").filter({ hasText: "The sweep is queued" })).toBeVisible();
});

test("the activity log shows an identity reveal clearly", async ({ page }) => {
  const { jobTitle, jobId } = needState("jobTitle", "jobId");
  await page.goto("/careers");
  await page.getByRole("link", { name: jobTitle }).click();
  await page.getByRole("link", { name: "Apply for this role" }).click();
  await page.getByLabel("Full name").fill(APPLICANT.name);
  await page.getByLabel("Email").fill(APPLICANT.email);
  await page.getByLabel(/drop your cv/i).setInputFiles({ name: "Bilal_CV.pdf", mimeType: "application/pdf", buffer: makePdf(APPLICANT.cv) });
  await page.getByLabel(/I have read this and agree/).check();
  await page.getByRole("button", { name: "Submit application" }).click();
  await expect(page.getByRole("heading", { name: "Application received" })).toBeVisible();

  await login(page, "recruiter");
  const applications = await (await page.request.get(`/api/jobs/${jobId}/applications`)).json();
  const applicationId = applications[0].id;
  saveState({ adminApplicationId: applicationId });
  const reveal = await apiPost(page, `/applications/${applicationId}/identity`);
  expect(reveal.ok()).toBe(true);

  await page.goto("/app/activity");
  await page.getByLabel("Action").selectOption("identity_revealed");
  await page.getByRole("button", { name: "Apply filters" }).click();
  const entry = page.locator('tr[data-action="identity_revealed"]').first();
  await expect(entry).toBeVisible();
  await expect(entry.getByText("Identity revealed")).toBeVisible();
  await expect(entry.getByRole("link", { name: `CV-${String(applicationId).padStart(6, "0")}` })).toBeVisible();
});

test("the fairness page warns when the sample is too small to compare", async ({ page }) => {
  const { jobTitle } = needState("jobTitle");
  await login(page, "admin");
  await page.goto("/app/fairness");
  await expect(page.getByRole("heading", { level: 1, name: "Fairness monitor" })).toBeVisible();
  await expect(page.getByLabel("Job")).toContainText(jobTitle);
  // One applicant is far below the ten a group needs, so every question says the sample is small.
  await expect(page.getByText("Small sample").first()).toBeVisible();
  await expect(page.getByText(/fewer than two groups have 10 or more people/).first()).toBeVisible();
});

for (const [width, height] of [
  [1440, 900],
  [390, 844],
]) {
  test(`the admin pages have no accessibility violations and no sideways scroll at ${width}px`, async ({ page }, testInfo) => {
    await page.setViewportSize({ width, height });
    await login(page, "admin");
    for (const [name, path] of [
      ["users", "/app/users"],
      ["retention", "/app/retention"],
      ["activity", "/app/activity"],
      ["fairness", "/app/fairness"],
    ]) {
      await page.goto(path);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      await page.waitForLoadState("networkidle");
      await checkA11y(page, testInfo, `${name}-${width}`);
      await expectNoSideScroll(page, name);
    }
  });
}

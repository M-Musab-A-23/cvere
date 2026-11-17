// Recruiter: log in, create a job, generate and approve the rubric (one weight edited), publish.
import { expect, test } from "@playwright/test";
import { checkA11y, login, saveState } from "./support/helpers.js";

test.describe.configure({ mode: "serial" });

const JOB_TITLE = "Backend Engineer (E2E)";

test("login page is accessible", async ({ page }, testInfo) => {
  await page.goto("/login");
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  await checkA11y(page, testInfo, "login");
});

test("recruiter creates a job, approves an edited rubric and publishes", async ({ page }, testInfo) => {
  await login(page, "recruiter");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await checkA11y(page, testInfo, "dashboard");

  await page.goto("/app/jobs/new");
  await page.getByRole("button", { name: "Save draft" }).click();
  await expect(page.getByText("Enter a job title.")).toBeVisible();

  await page.getByLabel("Title").fill(JOB_TITLE);
  await page.getByLabel("Department").fill("Engineering");
  await page.getByLabel("Location").fill("Islamabad");
  await page.getByLabel("Shortlist target").fill("2");
  await page
    .getByLabel("Description")
    .fill(
      "We are hiring a backend engineer to build Python APIs on PostgreSQL, shipped with Docker.\n" +
        "Requirements: Python is a must. Experience with REST APIs, PostgreSQL and Docker. " +
        "Clear written communication."
    );
  await page.getByRole("button", { name: "Save draft" }).click();
  await expect(page).toHaveURL(/\/app\/jobs\/\d+$/);
  const jobId = Number(page.url().match(/jobs\/(\d+)/)[1]);
  saveState({ jobId, jobTitle: JOB_TITLE });
  await expect(page.getByRole("heading", { name: JOB_TITLE })).toBeVisible();
  await expect(page.getByRole("button", { name: "Publish" })).toBeDisabled();

  await expect(page.getByText("Publishing is blocked until a rubric is approved")).toBeVisible();

  // The rubric is generated in the queue by the (fake) model, on the Rubric tab.
  await page.getByRole("tab", { name: "Rubric" }).click();
  await expect(page).toHaveURL(/\?tab=rubric$/);
  await page.getByRole("button", { name: "Generate rubric" }).click();
  const weight = page.getByLabel("Dimension 1 weight");
  await expect(weight).toBeVisible({ timeout: 60_000 });
  await expect(page.getByTitle(/Suggested by the local model/)).toHaveText(/Suggested/);
  await expect(page.getByText(/source: llm/)).toHaveCount(0);
  await expect(page.getByLabel("Dimension 1 name")).toHaveValue("Python");

  await weight.fill("50");
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByRole("button", { name: "Save changes" })).toBeDisabled();
  const saved = Number(await weight.inputValue());
  expect(saved).toBeGreaterThan(30); // 50% against the others, scaled to a total of 100%
  await expect(page.getByTestId("weight-total")).toContainText("Weight total: 100%");

  await page.getByRole("button", { name: "Approve", exact: true }).click();
  await page.getByRole("dialog", { name: "Approve this rubric" }).getByRole("button", { name: "Confirm approval" }).click();
  await expect(page.getByText(/approved by Rafia Recruiter/)).toBeVisible();

  await page.getByRole("button", { name: "Publish" }).click();
  await expect(page.getByRole("button", { name: "Close job" })).toBeVisible();
  await page.getByRole("tab", { name: "Overview" }).click();
  await expect(page.getByRole("link", { name: "View public posting" })).toBeVisible();
});

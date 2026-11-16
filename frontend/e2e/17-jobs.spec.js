// Jobs: a second job is created, its rubric edited and approved, and it is published; the first
// job's Applications tab lists blind codes and sorts, its Ranking tab groups by tier and compares
// two candidates; axe and no sideways scroll on the jobs pages at 1440 and 390.
import { expect, test } from "@playwright/test";
import { checkA11y, expectNoSideScroll, login, needState, saveState } from "./support/helpers.js";

test.describe.configure({ mode: "serial" });

const SECOND_JOB = "Platform Engineer (E2E)";

test("a recruiter creates a job, edits and approves its rubric and publishes it", async ({ page }, testInfo) => {
  await login(page, "recruiter");
  await page.goto("/app/jobs/new");
  await page.getByRole("button", { name: "Save draft" }).click();
  await expect(page.getByText("Enter a job title.")).toBeVisible();
  await expect(page.getByLabel("Title")).toBeFocused();
  await page.getByLabel("Title").fill(SECOND_JOB);
  await page
    .getByLabel("Description")
    .fill("We are hiring a platform engineer to run Python services on PostgreSQL with Docker. Python is a must.");
  await page.getByRole("button", { name: "Save draft" }).click();
  await expect(page).toHaveURL(/\/app\/jobs\/\d+$/);
  const secondJobId = Number(page.url().match(/jobs\/(\d+)/)[1]);
  saveState({ secondJobId });
  await expect(page.getByRole("button", { name: "Publish" })).toBeDisabled();
  await checkA11y(page, testInfo, "job-draft");

  await page.getByRole("tab", { name: "Rubric" }).click();
  await page.getByRole("button", { name: "Generate rubric" }).click();
  const weight = page.getByLabel("Dimension 1 weight");
  await expect(weight).toBeVisible({ timeout: 60_000 });
  await page.getByRole("switch", { name: "Dimension 1 must have" }).click();
  await expect(page.getByText(/^Edited: /).first()).toBeVisible();
  await page.getByText("Level descriptions 1 to 5").first().click();
  await page.getByLabel("Dimension 1 level 5").fill("Runs several production services with tests and monitoring.");
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Rubric saved" })).toBeVisible();
  await expect(page.getByLabel("Dimension 1 level 5")).toHaveValue("Runs several production services with tests and monitoring.");

  await page.getByRole("button", { name: "Approve", exact: true }).click();
  await page.getByRole("dialog", { name: "Approve this rubric" }).getByRole("button", { name: "Confirm approval" }).click();
  await expect(page.getByText(/approved by /)).toBeVisible();
  await page.getByRole("button", { name: "Publish" }).click();
  await expect(page.getByRole("button", { name: "Close job" })).toBeVisible();
  await expect(page.locator("main header").getByText("Open", { exact: true })).toBeVisible();
});

test("the jobs list filters by status and searches by title", async ({ page }) => {
  await login(page, "recruiter");
  await page.goto("/app/jobs");
  const table = page.getByRole("table", { name: "Jobs" });
  await expect(table.getByRole("link", { name: SECOND_JOB, exact: true })).toBeVisible();
  await page.getByRole("searchbox", { name: "Search jobs by title" }).fill("platform");
  await expect(table.getByRole("row")).toHaveCount(2);
  await page.getByRole("searchbox", { name: "Search jobs by title" }).fill("");
  await page.getByRole("radio", { name: /^Draft/ }).click();
  await expect(page.getByText("No jobs match")).toBeVisible();
  await page.getByRole("radio", { name: /^Open/ }).click();
  await expect(table.getByRole("link", { name: /Board|Pipeline board/ }).first()).toBeVisible();
});

test("the Applications tab lists blind codes and sorts by a column", async ({ page }) => {
  const { jobId } = needState("jobId");
  await login(page, "recruiter");
  await page.goto(`/app/jobs/${jobId}?tab=applications`);
  const table = page.getByRole("table", { name: /Applications/ });
  const codes = table.getByRole("link", { name: /^CV-\d{6}$/ });
  await expect(codes.first()).toBeVisible();
  // Names and emails are never listed.
  await expect(table).not.toContainText("@example.com");
  await table.getByRole("button", { name: "Candidate" }).click();
  await expect(table.getByRole("columnheader", { name: "Candidate" })).toHaveAttribute("aria-sort", "ascending");
  const texts = await codes.allTextContents();
  expect(texts).toEqual([...texts].sort());
});

test("the Ranking tab groups by tier and compares two candidates", async ({ page }, testInfo) => {
  const { jobId } = needState("jobId");
  await login(page, "recruiter");
  await page.goto(`/app/jobs/${jobId}?tab=ranking`);
  const table = page.getByRole("table", { name: "Ranking" });
  await expect(table.locator("tbody[data-tier]").first()).toBeVisible();
  await expect(table.getByRole("img", { name: /^Fit \d+, plausible range/ }).first()).toBeVisible();
  const boxes = table.getByRole("checkbox");
  await boxes.nth(0).check();
  await boxes.nth(1).check();
  await page.getByRole("button", { name: "Compare" }).click();
  const compare = page.getByRole("region", { name: "Compare candidates" });
  await expect(compare.getByRole("table")).toBeVisible();
  await expect(compare.getByRole("link", { name: /^CV-\d{6}$/ })).toHaveCount(2);
  await checkA11y(page, testInfo, "ranking-compare");
  await compare.getByRole("button", { name: "Close comparison" }).click();
  await expect(compare).toHaveCount(0);
});

for (const [width, height] of [
  [1440, 900],
  [390, 844],
]) {
  test(`the jobs pages have no accessibility violations and no sideways scroll at ${width}px`, async ({ page }, testInfo) => {
    const { jobId } = needState("jobId");
    await page.setViewportSize({ width, height });
    await login(page, "recruiter");
    for (const [name, path] of [
      ["jobs", "/app/jobs"],
      ["new-job", "/app/jobs/new"],
      ["job-overview", `/app/jobs/${jobId}`],
      ["job-rubric", `/app/jobs/${jobId}?tab=rubric`],
      ["job-applications", `/app/jobs/${jobId}?tab=applications`],
      ["job-ranking", `/app/jobs/${jobId}?tab=ranking`],
      ["job-interviews", `/app/jobs/${jobId}?tab=interviews`],
    ]) {
      await page.goto(path);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      await page.waitForLoadState("networkidle");
      await checkA11y(page, testInfo, `${name}-${width}`);
      await expectNoSideScroll(page, name);
    }
  });
}

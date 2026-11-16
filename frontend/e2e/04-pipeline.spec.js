// Pipeline: the queue parses, assesses and ranks both CVs; the Ranking tab shows tiers; both are
// shortlisted, with a written reason for the one the system did not suggest.
import { expect, test } from "@playwright/test";
import { checkA11y, login, needState, saveState } from "./support/helpers.js";

test.describe.configure({ mode: "serial" });

test("both CVs go through parse, assessment and ranking", async ({ page }, testInfo) => {
  const { jobId } = needState("jobId");
  await login(page, "recruiter");
  await page.goto(`/app/jobs/${jobId}?tab=ranking`);
  const table = page.getByRole("table", { name: "Ranking" });
  const rows = table.locator("[data-rank-row]");

  // Parse, verification (off), assessment and ranking run in the background queue.
  await expect
    .poll(
      async () => {
        await page.reload();
        await page.getByRole("heading", { name: "Ranking" }).waitFor();
        return (await table.count()) ? rows.count() : 0;
      },
      { timeout: 90_000, intervals: [2_000], message: "both candidates ranked" }
    )
    .toBe(2);

  const strongRow = rows.filter({ hasText: "Strong match" });
  await expect(strongRow).toHaveCount(1);
  await expect(strongRow).toContainText("Suggested");
  await expect(rows.nth(0)).toContainText("Strong match");
  const weakRow = rows.nth(1);
  await expect(weakRow).not.toContainText("Strong match");
  // The tier column: the fourth cell of the row.
  await expect(weakRow.getByRole("cell").nth(3)).toHaveText(/Possible match|Insufficient evidence|Unlikely match/);
  // The ranking is grouped by tier, strong matches first.
  await expect(table.locator("tbody[data-tier]").first()).toHaveAttribute("data-tier", "strong_match");
  await checkA11y(page, testInfo, "ranking-tab");

  const strongId = Number((await strongRow.getByRole("link").getAttribute("href")).split("/").pop());
  const weakId = Number((await weakRow.getByRole("link").getAttribute("href")).split("/").pop());
  saveState({ strongId, weakId });

  await page.getByRole("button", { name: /^Why .* is ranked here$/ }).first().click();
  await expect(page.locator("[data-explain-row]")).toBeVisible();
});

test("shortlisting needs a reason only against the suggestion", async ({ page }) => {
  const { jobId, strongId, weakId } = needState("jobId", "strongId", "weakId");
  await login(page, "recruiter");
  await page.goto(`/app/jobs/${jobId}?tab=ranking`);
  const rowOf = (id) =>
    page.locator("[data-rank-row]").filter({ has: page.locator(`a[href$="/candidates/${id}"]`) });
  const actions = page.getByRole("group", { name: "Actions for selected candidates" });

  // The suggested candidate: no reason asked.
  await rowOf(strongId).getByRole("checkbox").check();
  await actions.getByRole("button", { name: "Shortlist", exact: true }).click();
  let dialog = page.getByRole("dialog");
  await expect(dialog.getByRole("heading", { name: "Shortlist 1 candidate" })).toBeVisible();
  await expect(dialog.getByLabel("Reason")).toHaveCount(0);
  await dialog.getByRole("button", { name: "Confirm" }).click();
  await expect(dialog).toHaveCount(0);
  await expect(rowOf(strongId)).toContainText("Shortlisted");

  // Not suggested: the decision needs a written reason of at least 10 characters.
  await rowOf(strongId).getByRole("checkbox").uncheck();
  await rowOf(weakId).getByRole("checkbox").check();
  await actions.getByRole("button", { name: "Shortlist", exact: true }).click();
  dialog = page.getByRole("dialog");
  await expect(dialog.getByText(/The system did not suggest/)).toBeVisible();
  await dialog.getByRole("button", { name: "Confirm" }).click();
  await expect(dialog.getByRole("button", { name: "Confirm" })).toBeDisabled();
  await dialog.getByLabel("Reason").fill("Worth a conversation about the course project.");
  await dialog.getByRole("button", { name: "Confirm" }).click();
  await expect(dialog).toHaveCount(0);
  await expect(rowOf(weakId)).toContainText("Shortlisted");
});

test("board and candidate page show the shortlisted candidates", async ({ page }, testInfo) => {
  const { jobId, strongId, weakId } = needState("jobId", "strongId", "weakId");
  await login(page, "recruiter");
  await page.goto(`/app/jobs/${jobId}/board`);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  // Both candidates are in the Shortlisted lane, shown by their blinded codes.
  const shortlisted = page.getByRole("region", { name: "Shortlisted" });
  await expect(shortlisted.getByRole("group", { name: /^CV-\d+$/ })).toHaveCount(2);
  await expect(shortlisted.getByRole("link", { name: `CV-${String(strongId).padStart(6, "0")}` })).toBeVisible();
  await expect(shortlisted.getByRole("link", { name: `CV-${String(weakId).padStart(6, "0")}` })).toBeVisible();
  await checkA11y(page, testInfo, "board");

  await page.goto(`/app/candidates/${strongId}`);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await checkA11y(page, testInfo, "candidate-page");

  // The self-ID answers the weak candidate kept (03-self-id) are never shown to staff.
  await page.goto(`/app/candidates/${weakId}`);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expect(page.locator("main")).not.toContainText(/Under 25|Help us check our process/);
});

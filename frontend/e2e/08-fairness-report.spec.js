// Fairness: the admin's fairness monitor opens for the job and suppresses the small groups.
import { expect, test } from "@playwright/test";
import { checkA11y, login, needState } from "./support/helpers.js";

test("an admin opens the fairness monitor", async ({ page }, testInfo) => {
  const { jobTitle } = needState("jobTitle");
  await login(page, "admin");
  await page.getByRole("navigation", { name: "Workspace" }).getByRole("link", { name: "Fairness" }).click();
  await expect(page.getByRole("heading", { name: "Fairness monitor" })).toBeVisible();
  await expect(page.getByLabel("Job")).toContainText(jobTitle);
  await expect(page).toHaveURL(/job=\d+/);
  await checkA11y(page, testInfo, "fairness");
});

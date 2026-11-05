// Fairness: the optional self-identification section of the status page saves, changes and
// removes the candidate's answers.
import { expect, test } from "@playwright/test";
import { checkA11y, needState } from "./support/helpers.js";

test.describe.configure({ mode: "serial" });

const SECTION = "Help us check our process is fair";

test("a candidate saves, updates and removes self-ID answers", async ({ page }, testInfo) => {
  const { strongToken } = needState("strongToken");
  await page.goto(`/status/${strongToken}`);
  const card = page.getByRole("region", { name: SECTION });
  await expect(card.getByLabel("Gender")).toHaveValue("prefer_not");
  await expect(card.getByLabel("Age")).toHaveValue("prefer_not");

  await card.getByLabel("Gender").selectOption({ label: "Woman" });
  await card.getByLabel("Age").selectOption({ label: "25 to 34" });
  await card.getByLabel(/first in your family/).selectOption({ label: "Yes" });
  await card.getByRole("button", { name: "Save my answers" }).click();
  await expect(card.getByText("Thank you. Your answers are saved.")).toBeVisible();
  await checkA11y(page, testInfo, "status-self-id");

  await page.reload();
  await expect(card.getByLabel("Gender")).toHaveValue("woman");
  await expect(card.getByLabel("Age")).toHaveValue("25_34");
  await expect(card.getByText(/Answers saved/)).toBeVisible();

  await card.getByLabel(/have a disability/).selectOption({ label: "No" });
  await card.getByRole("button", { name: "Update my answers" }).click();
  await expect(card.getByText("Thank you. Your answers are saved.")).toBeVisible();

  await card.getByRole("button", { name: "Remove my answers" }).click();
  await expect(card.getByText("Your answers have been removed.")).toBeVisible();
  await page.reload();
  await expect(card.getByLabel("Gender")).toHaveValue("prefer_not");
  await expect(card.getByLabel(/have a disability/)).toHaveValue("prefer_not");
  await expect(card.getByRole("button", { name: "Remove my answers" })).toHaveCount(0);
});

test("the other candidate keeps answers", async ({ page }) => {
  const { weakToken } = needState("weakToken");
  await page.goto(`/status/${weakToken}`);
  const card = page.getByRole("region", { name: SECTION });
  await card.getByLabel("Gender").selectOption({ label: "Man" });
  await card.getByLabel("Age").selectOption({ label: "Under 25" });
  await card.getByRole("button", { name: "Save my answers" }).click();
  await expect(card.getByText("Thank you. Your answers are saved.")).toBeVisible();
  // 04-pipeline checks that the candidate's page in the workspace does not show them.
});

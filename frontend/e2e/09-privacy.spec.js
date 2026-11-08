// Privacy: security headers on the API, then a candidate downloads their data and deletes the
// application before any decision (it is withdrawn and the personal data removed).
import { expect, test } from "@playwright/test";
import { CANDIDATES, checkA11y, makePdf, needState } from "./support/helpers.js";

test.describe.configure({ mode: "serial" });

const LEAVER = {
  name: "Chen Wei",
  email: "chen.wei@example.com",
  cv: [
    "Chen Wei",
    "chen.wei@example.com",
    "Backend Engineer, Harbor Systems, Jan 2022 to Present",
    "Skills: Python, Docker",
  ],
};

test("the API sends security headers and a closed content security policy", async ({ request }) => {
  const response = await request.get("/api/health");
  expect(response.ok()).toBeTruthy();
  const headers = response.headers();
  expect(headers["x-content-type-options"]).toBe("nosniff");
  expect(headers["referrer-policy"]).toBe("strict-origin-when-cross-origin");
  expect(headers["permissions-policy"]).toContain("camera=()");
  expect(headers["content-security-policy"]).toContain("default-src 'none'");
  expect(headers["content-security-policy"]).toContain("frame-ancestors 'none'");
});

test("a candidate downloads their data, then deletes the application and is withdrawn", async ({ page }, testInfo) => {
  const { jobTitle } = needState("jobTitle");
  const problems = [];
  page.on("console", (msg) => {
    if (msg.type() === "error") problems.push(msg.text());
  });

  await page.goto("/careers");
  await page.getByRole("link", { name: jobTitle }).click();
  await page.getByRole("link", { name: "Apply for this role" }).click();
  await page.getByLabel("Full name").fill(LEAVER.name);
  await page.getByLabel("Email").fill(LEAVER.email);
  await page.getByLabel(/drop your cv/i).setInputFiles({
    name: "Chen_Wei_CV.pdf",
    mimeType: "application/pdf",
    buffer: makePdf(LEAVER.cv),
  });
  await page.getByLabel(/I have read this and agree/).check();
  await page.getByRole("button", { name: "Submit application" }).click();
  await expect(page.getByRole("heading", { name: "Application received" })).toBeVisible();
  const token = (await page.getByTestId("status-link").textContent()).split("/status/")[1];
  expect(token).toBeTruthy();

  await page.goto(`/status/${token}`);
  const card = page.getByRole("region", { name: "Your data" });
  await expect(card).toBeVisible();

  // Download: confirmed first, then a JSON file is saved.
  await card.getByRole("button", { name: "Download my data" }).click();
  const downloading = page.waitForEvent("download");
  await card.getByRole("button", { name: "Yes, download" }).click();
  const download = await downloading;
  expect(download.suggestedFilename()).toMatch(/\.json$/);
  await expect(card.getByText(/A copy of your data has been downloaded/)).toBeVisible();

  // Delete: before a decision it withdraws the application, and needs the box ticked.
  await card.getByRole("button", { name: "Delete my application" }).click();
  const confirm = card.getByRole("group", { name: "Confirm deletion" });
  await expect(confirm).toContainText("withdraws your application");
  const yes = confirm.getByRole("button", { name: "Yes, delete my application" });
  await expect(yes).toBeDisabled();
  await checkA11y(page, testInfo, "status-delete-confirm");
  await confirm.getByLabel("I understand that this cannot be undone").check();
  await yes.click();
  await expect(page.getByText("Your application has been withdrawn and your personal data removed.")).toBeVisible();
  await expect(page.getByRole("region", { name: "Your data" })).toHaveCount(0);

  // The status link stops working.
  await page.goto(`/status/${token}`);
  await expect(page.getByText("We could not find an application for this link.")).toBeVisible();

  // Nothing the page loaded was blocked by the content security policy.
  expect(problems.filter((m) => /Content Security Policy/i.test(m))).toEqual([]);
});

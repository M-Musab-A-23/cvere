// Public pages, signed out: nothing red in the console and no failed request. An anonymous visitor
// must not trigger a 401 from the who-am-I call.
import { expect, test } from "@playwright/test";
import { needState } from "./support/helpers.js";

test.use({ storageState: { cookies: [], origins: [] } });

function watch(page) {
  const problems = [];
  page.on("console", (m) => m.type() === "error" && problems.push(`console: ${m.text()}`));
  page.on("pageerror", (e) => problems.push(`page error: ${e.message}`));
  page.on("requestfailed", (r) => problems.push(`failed: ${r.method()} ${r.url()} ${r.failure()?.errorText}`));
  page.on("response", (r) => r.status() >= 400 && problems.push(`HTTP ${r.status()}: ${r.url()}`));
  const calls = [];
  page.on("request", (r) => calls.push(new URL(r.url()).pathname));
  return { problems, calls };
}

test("the home page, careers list and a job page are clean when signed out", async ({ page }) => {
  const { jobId, jobTitle } = needState("jobId", "jobTitle");
  const { problems, calls } = watch(page);

  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await page.waitForLoadState("networkidle");

  await page.goto("/careers");
  await expect(page.getByRole("heading", { level: 1, name: "Open roles" })).toBeVisible();
  await page.waitForLoadState("networkidle");

  await page.goto(`/careers/${jobId}`);
  await expect(page.getByRole("heading", { level: 1, name: jobTitle })).toBeVisible();
  await page.waitForLoadState("networkidle");

  expect(calls).not.toContain("/api/auth/me");
  expect(problems).toEqual([]);
  // The staff workspace is a separate download: a visitor to the public pages never asks for it.
  const staff = calls.filter((p) => /\/(pages\/app|pages\/dashboard|components\/app)\/|\/assets\/(AppLayout|Dashboard|JobPage|CandidatePage|BoardPage)-/.test(p));
  expect(staff).toEqual([]);
});

test("an expired session still ends at the sign-in page", async ({ page, context, baseURL }) => {
  // A stale login cookie: the app asks, gets a 401 and sends the visitor to sign in.
  await context.addCookies([{ name: "cvere_csrf", value: "stale", url: baseURL }]);
  await page.goto("/app/jobs");
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
});

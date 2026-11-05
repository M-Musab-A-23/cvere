// Permissions: an interviewer cannot open the recruiter pages, and logging out returns to /login.
import { expect, test } from "@playwright/test";
import { login, logout, needState } from "./support/helpers.js";

const NO_ACCESS = "You do not have access to this page";

test("an interviewer cannot open recruiter pages", async ({ page }) => {
  const { jobId, strongId } = needState("jobId", "strongId");
  await login(page, "interviewer1");
  // The workspace home of an interviewer is the job list, not the dashboard.
  await expect(page).toHaveURL(/\/recruiter\/jobs$/);
  await expect(page.getByRole("navigation", { name: "Workspace" }).getByRole("link", { name: "Dashboard" })).toHaveCount(0);

  for (const path of [
    `/recruiter/jobs/${jobId}/board`,
    "/recruiter/jobs/new",
    "/recruiter/activity",
    "/recruiter/reviews",
    "/recruiter/users",
    "/recruiter/approvals",
    "/recruiter/fairness",
  ]) {
    await page.goto(path);
    await expect(page.getByText(NO_ACCESS), path).toBeVisible();
  }

  // On the job page an interviewer sees the candidates only, not the rubric or the ranking.
  await page.goto(`/recruiter/jobs/${jobId}?tab=ranking`);
  const tabs = page.getByRole("tablist", { name: "Job sections" });
  await expect(tabs.getByRole("tab")).toHaveText(["Applications"]);
  await expect(page.getByRole("heading", { name: "Ranking" })).toHaveCount(0);

  // The server refuses the same data.
  expect((await page.request.get(`/api/jobs/${jobId}/ranking`)).status()).toBe(403);
  expect((await page.request.get(`/api/applications/${strongId}/decision-packet`)).status()).toBe(403);
  expect((await page.request.get("/api/fairness/summary")).status()).toBe(403);
});

test("logging out returns to /login and the workspace needs a login again", async ({ page }) => {
  await login(page, "recruiter");
  await logout(page);
  await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible();
  await page.goto("/recruiter");
  await expect(page).toHaveURL(/\/login$/);
  expect((await page.request.get("/api/auth/me")).status()).toBe(401);
});

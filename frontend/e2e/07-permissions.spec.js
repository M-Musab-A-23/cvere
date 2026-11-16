// Permissions: an interviewer cannot open the recruiter pages, and logging out returns to /login.
import { expect, test } from "@playwright/test";
import { login, logout, needState } from "./support/helpers.js";

const NO_ACCESS = "You do not have access to this page";

test("an interviewer cannot open recruiter pages", async ({ page }) => {
  const { jobId, strongId } = needState("jobId", "strongId");
  await login(page, "interviewer1");
  // The workspace home of an interviewer is the job list, not the dashboard.
  await expect(page).toHaveURL(/\/app\/jobs$/);
  await expect(page.getByRole("navigation", { name: "Workspace" }).getByRole("link", { name: "Dashboard" })).toHaveCount(0);

  for (const path of [
    `/app/jobs/${jobId}/board`,
    "/app/jobs/new",
    "/app/activity",
    "/app/reviews",
    "/app/users",
    "/app/approvals",
    "/app/fairness",
  ]) {
    await page.goto(path);
    await expect(page.getByText(NO_ACCESS), path).toBeVisible();
  }

  // On the job page an interviewer sees the candidates only, not the rubric or the ranking.
  await page.goto(`/app/jobs/${jobId}?tab=ranking`);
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
  await page.goto("/app");
  await expect(page).toHaveURL(/\/login$/);
  expect((await page.request.get("/api/auth/me")).status()).toBe(401);
});

// The workspace used to live under /recruiter. Every old address still works: it is replaced (not
// pushed) with the same page under /app, with its parameters and query string.
const OLD_PATHS = [
  ["/recruiter", "/app"],
  ["/recruiter/jobs", "/app/jobs"],
  ["/recruiter/jobs/new", "/app/jobs/new"],
  ["/recruiter/jobs/:job", "/app/jobs/:job"],
  ["/recruiter/jobs/:job?tab=ranking", "/app/jobs/:job?tab=ranking"],
  ["/recruiter/jobs/:job/board", "/app/jobs/:job/board"],
  ["/recruiter/applications/:app", "/app/candidates/:app"],
  ["/recruiter/applications/:app?tab=decision", "/app/candidates/:app?tab=decision"],
  ["/app/applications/:app?tab=verification", "/app/candidates/:app?tab=verification"],
  ["/recruiter/interviews", "/app/interviews"],
  ["/recruiter/interviews/9999", "/app/interviews/9999"],
  ["/recruiter/activity", "/app/activity"],
  ["/recruiter/reviews", "/app/reviews"],
  ["/recruiter/approvals", "/app/approvals"],
  ["/recruiter/users", "/app/users"],
  ["/recruiter/fairness?job=1", "/app/fairness?job=1"],
  ["/recruiter/retention", "/app/retention"],
];

for (const [from, to] of OLD_PATHS) {
  test(`the old address ${from} redirects to ${to}`, async ({ page }) => {
    const { jobId, strongId } = needState("jobId", "strongId");
    const fill = (path) => path.replace(":job", jobId).replace(":app", strongId);
    await login(page, "admin");
    await page.goto("/app/activity");
    await page.goto(fill(from));
    await expect(page).toHaveURL((url) => `${url.pathname}${url.search}` === fill(to));
    // Replaced, not pushed: Back goes to the page before, not to the old address.
    await page.goBack();
    await expect(page).toHaveURL(/\/app\/activity$/);
  });
}

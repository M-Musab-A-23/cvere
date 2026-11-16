// Approvals and review requests: the proposer of an offer cannot approve it, a second admin does and
// the sidebar count drops; a review request is resolved with a note and its count drops too.
// 06 runs the real decisions, approval and review on the server (and checks the server refuses a
// self-approval). Its candidates are decided by now, so here the lists and counts are stood in for
// and the pages are what is under test.
import { expect, test } from "@playwright/test";
import { checkA11y, expectNoSideScroll, login } from "./support/helpers.js";

test.describe.configure({ mode: "serial" });

const nav = (page) => page.getByRole("navigation", { name: "Workspace" });

function offer(id, proposerId, proposer) {
  return {
    id,
    application_id: 900 + id,
    label: `CV-000${900 + id}`,
    job_title: "Backend Engineer (E2E)",
    proposed_by: proposer,
    proposed_by_id: proposerId,
    proposed_at: "2026-11-10T09:00:00",
    reason: "Both interviewers recommend the candidate and the CV evidence is strong.",
    against_panel: false,
    combined_fit: 72,
    cv_fit: 65,
    recommendations: { strong_yes: 1, yes: 1, no: 0, strong_no: 0 },
    panel_majority: "yes",
    dimensions: [],
    open_issues: [],
    brief: null,
  };
}

// The dashboard answer, with the waiting offers and review requests set to what the test needs.
async function standInCounts(page, counts) {
  await page.route(/\/api\/dashboard$/, async (route) => {
    const response = await route.fetch();
    const body = await response.json();
    const attention = { ...body.attention };
    attention.offers_awaiting_approval = Array.from({ length: counts.offers }, (_, i) => ({ decision_id: i + 1, own: false }));
    attention.review_requests = Array.from({ length: counts.reviews }, (_, i) => ({ review_id: i + 1, application_id: 1, label: "CV-000001" }));
    await route.fulfill({ response, json: { ...body, attention } });
  });
}

test("the proposer of an offer cannot approve it, and is told why", async ({ page }) => {
  await login(page, "admin");
  const me = await (await page.request.get("/api/auth/me")).json();
  await page.route(/\/api\/decisions\/pending$/, (route) => route.fulfill({ json: [offer(1, me.id, me.full_name)] }));
  await page.goto("/app/approvals");
  const card = page.getByRole("article", { name: "Offer for CV-000901" });
  await expect(card.getByText("You proposed this offer, so another admin has to approve it.")).toBeVisible();
  await expect(card.getByRole("button", { name: "Approve the offer" })).toHaveCount(0);
  await expect(card.getByRole("button", { name: "Return with a note" })).toHaveCount(0);
});

test("a second admin approves an offer and the sidebar count drops", async ({ page }, testInfo) => {
  const counts = { offers: 1, reviews: 0 };
  let approved = false;
  await login(page, "approver");
  await standInCounts(page, counts);
  await page.route(/\/api\/decisions\/pending$/, (route) => route.fulfill({ json: approved ? [] : [offer(2, 999, "Another Admin")] }));
  await page.route(/\/api\/decisions\/2\/approve$/, (route) => {
    approved = true;
    counts.offers = 0;
    return route.fulfill({ json: { id: 2, status: "approved" } });
  });
  await page.goto("/app/approvals");
  await expect(nav(page).getByRole("link", { name: /^Approvals\W+1$/ })).toBeVisible();
  const card = page.getByRole("article", { name: "Offer for CV-000902" });
  await expect(card).toContainText("proposed by Another Admin");
  await checkA11y(page, testInfo, "approvals-pending");
  await card.getByRole("button", { name: "Approve the offer" }).click();
  const dialog = page.getByRole("dialog", { name: "Approve the offer for CV-000902" });
  await dialog.getByRole("button", { name: "Approve the offer" }).click();
  await expect(page.getByText("No offers are waiting")).toBeVisible();
  await expect(nav(page).getByRole("link", { name: /^Approvals\W+0$/ })).toBeVisible();
});

test("returning an offer needs a note", async ({ page }) => {
  await login(page, "approver");
  await page.route(/\/api\/decisions\/pending$/, (route) => route.fulfill({ json: [offer(3, 999, "Another Admin")] }));
  let returned = null;
  await page.route(/\/api\/decisions\/3\/return$/, (route) => {
    returned = route.request().postDataJSON();
    return route.fulfill({ json: { id: 3, status: "returned" } });
  });
  await page.goto("/app/approvals");
  await page.getByRole("article", { name: "Offer for CV-000903" }).getByRole("button", { name: "Return with a note" }).click();
  const dialog = page.getByRole("dialog", { name: "Return the offer for CV-000903" });
  await dialog.getByRole("button", { name: "Return with a note" }).click();
  await expect(dialog.getByText(/Write a note of at least 10 characters/)).toBeVisible();
  expect(returned).toBeNull();
  await dialog.getByLabel(/Note/).fill("Check the salary band with finance first.");
  await dialog.getByRole("button", { name: "Return with a note" }).click();
  await expect(dialog).toHaveCount(0);
  expect(returned).toEqual({ note: "Check the salary band with finance first." });
});

test("a review request is resolved with a note and the sidebar count drops", async ({ page }, testInfo) => {
  const counts = { offers: 0, reviews: 1 };
  let resolved = null;
  await login(page, "recruiter");
  await standInCounts(page, counts);
  await page.route(/\/api\/review-requests\?status=open$/, (route) =>
    route.fulfill({
      json: resolved
        ? []
        : [
            {
              id: 7,
              application_id: 950,
              label: "CV-000950",
              job_title: "Backend Engineer (E2E)",
              created_at: "2026-11-12T09:00:00",
              message: "Could someone look at my newer projects?",
              status: "open",
            },
          ],
    })
  );
  await page.route(/\/api\/review-requests\/7\/resolve$/, (route) => {
    resolved = route.request().postDataJSON();
    counts.reviews = 0;
    return route.fulfill({ json: { id: 7, status: "resolved" } });
  });
  await page.goto("/app/reviews");
  await expect(nav(page).getByRole("link", { name: /^Review requests\W+1$/ })).toBeVisible();
  const card = page.getByRole("article", { name: "Review request for CV-000950" });
  const resolve = card.getByRole("button", { name: "Resolve the request" });
  await expect(resolve).toBeDisabled();
  await checkA11y(page, testInfo, "review-requests-open");
  await card.getByLabel("Response to the candidate").fill("A second recruiter read the scorecards again and the decision stands.");
  await resolve.click();
  await expect(page.getByText("No review requests")).toBeVisible();
  expect(resolved).toEqual({ outcome: "upheld", response: "A second recruiter read the scorecards again and the decision stands." });
  await expect(nav(page).getByRole("link", { name: /^Review requests\W+0$/ })).toBeVisible();
});

for (const [width, height] of [
  [1440, 900],
  [390, 844],
]) {
  test(`approvals and review requests have no accessibility violations and no sideways scroll at ${width}px`, async ({ page }, testInfo) => {
    await page.setViewportSize({ width, height });
    await login(page, "admin");
    for (const [name, path] of [
      ["approvals", "/app/approvals"],
      ["reviews", "/app/reviews"],
    ]) {
      await page.goto(path);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      await page.waitForLoadState("networkidle");
      await checkA11y(page, testInfo, `${name}-${width}`);
      await expectNoSideScroll(page, name);
    }
  });
}

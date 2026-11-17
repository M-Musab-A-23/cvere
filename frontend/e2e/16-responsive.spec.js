// Every route, as a visitor and as each role, at phone, tablet, laptop, desktop and a real 1080p
// browser window: the page never scrolls sideways, axe finds nothing serious, and on a phone every
// button in the page is at least 40px tall. Wide tables and lanes scroll inside their own container.
import { expect, test } from "@playwright/test";
import { checkA11y, expectNoSideScroll, login, needState } from "./support/helpers.js";

test.describe.configure({ mode: "serial" });

const SIZES = [
  [390, 844],
  [768, 1024],
  [1280, 800],
  [1440, 900],
  [1920, 930],
];

function routes(who, state) {
  const { jobId, strongId, strongToken } = state;
  const visitor = ["/", "/careers", `/careers/${jobId}`, `/careers/${jobId}/apply`, "/login", "/register", `/status/${strongToken}`];
  const staff = [
    "/app",
    "/app/jobs",
    "/app/jobs/new",
    `/app/jobs/${jobId}`,
    `/app/jobs/${jobId}?tab=rubric`,
    `/app/jobs/${jobId}?tab=applications`,
    `/app/jobs/${jobId}?tab=ranking`,
    `/app/jobs/${jobId}?tab=interviews`,
    `/app/jobs/${jobId}/board`,
    "/app/pipeline",
    `/app/candidates/${strongId}`,
    `/app/candidates/${strongId}?tab=cv`,
    `/app/candidates/${strongId}?tab=decision`,
    "/app/interviews",
    "/app/reviews",
    "/app/activity",
  ];
  const admin = ["/app/approvals", "/app/users", "/app/fairness", "/app/retention"];
  if (who === "visitor") return visitor;
  if (who === "interviewer1") return ["/app/jobs", `/app/jobs/${jobId}`, "/app/interviews"];
  if (who === "admin") return [...staff, ...admin];
  return staff;
}

// Buttons in the page (not the sidebar or the top bar) that are shorter than 40px on a phone.
async function smallTargets(page) {
  return page.evaluate(() =>
    Array.from(document.querySelectorAll("main button, [role=dialog] button"))
      .filter((el) => el.getAttribute("role") !== "switch")
      .map((el) => ({ el, box: el.getBoundingClientRect() }))
      .filter(({ box }) => box.width > 0 && box.height > 0 && box.height < 39.5)
      .map(({ el, box }) => `${el.textContent?.trim() || el.getAttribute("aria-label")} (${Math.round(box.height)}px)`)
  );
}

for (const who of ["visitor", "admin", "recruiter", "interviewer1"]) {
  for (const [width, height] of SIZES) {
    test(`${who} at ${width}x${height}: no sideways scroll, no axe violations, touch targets`, async ({ page }, testInfo) => {
      const state = needState("jobId", "strongId", "strongToken");
      // The time grows with the routes: each one loads, settles and (at two sizes) runs axe. The
      // admin sees 20 routes, a visitor 7, so the limit is per route rather than one number.
      test.setTimeout(Math.max(240_000, routes(who, state).length * 20_000));
      await page.setViewportSize({ width, height });
      if (who !== "visitor") await login(page, who);
      for (const path of routes(who, state)) {
        await page.goto(path);
        await expect(page.getByRole("heading", { level: 1 }).first(), path).toBeVisible();
        await expectNoSideScroll(page, path);
        // axe at every size would repeat the same findings; it runs at the phone and desktop sizes,
        // where the layout differs most.
        if (width === 390 || width === 1440) await checkA11y(page, testInfo, `${who}-${width}-${path.replace(/[^a-z0-9]+/gi, "-")}`);
        if (width === 390 && who !== "visitor") expect(await smallTargets(page), path).toEqual([]);
      }
    });
  }
}

test("nothing overlaps the top bar while the page scrolls", async ({ page }) => {
  const { jobId } = needState("jobId");
  await page.setViewportSize({ width: 1440, height: 700 });
  await login(page, "admin");
  await page.goto(`/app/jobs/${jobId}?tab=ranking`);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  const bar = await page.getByRole("banner").first().boundingBox();
  await page.locator("main").evaluate((m) => m.scrollTo(0, m.scrollHeight));
  const main = await page.locator("main").boundingBox();
  // The page scrolls inside the panel, which starts below the top bar.
  expect(main.y).toBeGreaterThanOrEqual(bar.y + bar.height);
});

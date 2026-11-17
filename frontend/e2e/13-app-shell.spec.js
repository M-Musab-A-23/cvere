// The app shell: the sidebar for each role, keyboard use, the drawer on a phone, accessibility and
// horizontal overflow at the sizes the design covers.
import { expect, test } from "@playwright/test";
import { checkA11y, login, logout } from "./support/helpers.js";

const nav = (page) => page.getByRole("navigation", { name: "Workspace" });
const navNames = (page) => nav(page).getByRole("link").evaluateAll((links) => links.map((a) => a.textContent.replace(/[\s,]*\d+$/, "").trim()));

const VISIBLE = {
  admin: [
    "Dashboard",
    "Jobs",
    "Activity",
    "Pipeline board",
    "Interviews",
    "Review requests",
    "Approvals",
    "Fairness",
    "Users",
    "Data retention",
  ],
  recruiter: ["Dashboard", "Jobs", "Activity", "Pipeline board", "Interviews", "Review requests"],
  interviewer1: ["Jobs", "Interviews"],
};

for (const [who, items] of Object.entries(VISIBLE)) {
  test(`the sidebar shows ${who} only the pages they may open`, async ({ page }) => {
    await login(page, who);
    await expect(nav(page).getByRole("link")).toHaveCount(items.length);
    expect(await navNames(page)).toEqual(items);
    // Pages that do not exist yet are not listed.
    await expect(nav(page).getByRole("link", { name: /Evaluation/ })).toHaveCount(0);
    await logout(page);
  });
}

test("the sidebar can be used with the keyboard alone", async ({ page }) => {
  await login(page, "admin");
  await page.goto("/app");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  const links = nav(page).getByRole("link");
  // The skip link comes first; then the sidebar in reading order.
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Skip to content" })).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(links.nth(0)).toBeFocused();
  await expect(links.nth(0)).toHaveAttribute("aria-current", "page");
  await page.keyboard.press("Tab");
  await expect(links.nth(1)).toBeFocused();
  // The focus ring is drawn for keyboard users.
  const outline = await links.nth(1).evaluate((el) => getComputedStyle(el).outlineStyle);
  expect(outline).not.toBe("none");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/app\/jobs$/);
  await expect(links.nth(1)).toHaveAttribute("aria-current", "page");
  await expect(links.nth(0)).not.toHaveAttribute("aria-current", "page");
  // Shift+Tab goes back up the list.
  await page.keyboard.press("Shift+Tab");
  await expect(links.nth(0)).toBeFocused();
});

test("the skip link moves focus to the main panel, which scrolls with the keyboard", async ({ page }) => {
  // The panel scrolls inside itself, so it takes the focus itself: a page with little or nothing
  // focusable in it (My interviews for an admin with no interviews) can still be scrolled.
  await page.setViewportSize({ width: 390, height: 560 });
  await login(page, "admin");
  await page.goto("/app/interviews");
  await expect(page.getByRole("heading", { name: "My availability" })).toBeVisible();
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Skip to content" })).toBeFocused();
  await page.keyboard.press("Enter");
  const main = page.getByRole("main", { name: "Main content" });
  await expect(main).toBeFocused();
  expect(await main.evaluate((el) => getComputedStyle(el).outlineStyle)).not.toBe("none");
  expect(await main.evaluate((el) => el.scrollHeight > el.clientHeight)).toBe(true);
  await page.keyboard.press("End");
  await expect.poll(() => main.evaluate((el) => el.scrollTop)).toBeGreaterThan(0);
});

test("the sidebar is a drawer on a phone", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await login(page, "admin");
  await page.goto("/app");
  await expect(nav(page)).toHaveCount(0);
  const menu = page.getByRole("button", { name: "Open menu" });
  await menu.click();
  const drawer = page.getByRole("dialog", { name: "Menu" });
  await expect(drawer).toBeVisible();
  await expect(menu).toHaveAttribute("aria-expanded", "true");
  await expect(drawer.getByRole("navigation", { name: "Workspace" }).getByRole("link")).toHaveCount(10);

  // Focus is inside the drawer and stays there while tabbing around it.
  for (let i = 0; i < 14; i++) {
    await page.keyboard.press("Tab");
    expect(await drawer.evaluate((el) => el.contains(document.activeElement))).toBe(true);
  }

  await page.keyboard.press("Escape");
  await expect(drawer).toHaveCount(0);
  await expect(menu).toBeFocused();
  await expect(menu).toHaveAttribute("aria-expanded", "false");

  // Following a link closes it.
  await menu.click();
  await page.getByRole("dialog", { name: "Menu" }).getByRole("link", { name: "Jobs" }).click();
  await expect(page).toHaveURL(/\/app\/jobs$/);
  await expect(page.getByRole("dialog")).toHaveCount(0);
});

test("the sidebar shows icons only at 1024px, with the names as tooltips", async ({ page }) => {
  await page.setViewportSize({ width: 1024, height: 800 });
  await login(page, "admin");
  await page.goto("/app");
  await expect(page.getByText("Recruiter workspace")).toHaveCount(0);
  const jobs = nav(page).getByRole("link", { name: /^Jobs/ });
  await jobs.hover();
  await expect(jobs.getByText(/^Jobs/)).toBeVisible();
});

for (const width of [1440, 390]) {
  test(`axe finds no violations on /app at ${width}px`, async ({ page }, testInfo) => {
    await page.setViewportSize({ width, height: width === 390 ? 844 : 960 });
    await login(page, "admin");
    await page.goto("/app");
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await expect(page.getByRole("status", { name: "Loading the dashboard" })).toHaveCount(0);
    await checkA11y(page, testInfo, `app-shell-${width}`);
  });
}

for (const width of [390, 768, 1280, 1440]) {
  test(`nothing scrolls sideways at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await login(page, "admin");
    for (const path of ["/app", "/app/jobs"]) {
      await page.goto(path);
      await expect(page.getByRole("main")).toBeVisible();
      await page.waitForTimeout(700); // the page fades in
      const sideways = await page.evaluate(() => {
        const main = document.querySelector("main");
        return {
          page: document.documentElement.scrollWidth - window.innerWidth,
          panel: main.scrollWidth - main.clientWidth,
        };
      });
      expect(sideways, `${path} at ${width}px`).toEqual({ page: 0, panel: 0 });
    }
  });
}

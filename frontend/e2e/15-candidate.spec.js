// The candidate page: opened from the board, the tabs with the mouse and the arrow keys, J and K
// through the ranking, showing and hiding the identity, rejecting from the header with a reason,
// what an interviewer sees, accessibility and horizontal overflow.
import { expect, test } from "@playwright/test";
import { checkA11y, login, needState, saveState, waitUntilSettled } from "./support/helpers.js";

test.describe.configure({ mode: "serial" });

test.use({ viewport: { width: 1440, height: 900 } });

const STAFF_TABS = ["Overview", "Assessment", "Verification", "CV", "Interviews", "Decision", "Notes", "Timeline"];
const INTERVIEWER_TABS = ["Assessment", "Verification", "Interviews", "Notes"];
const REASON = "The portfolio did not show the depth the role needs.";

const tab = (page, name) => page.getByRole("tab", { name, exact: true });
const actions = (page) => page.getByRole("group", { name: "Candidate actions" });

async function openCandidate(page, query = "") {
  const { candidateId } = needState("candidateId");
  await page.goto(`/app/candidates/${candidateId}${query}`);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expect(page.getByRole("tablist", { name: "Candidate sections" })).toBeVisible();
}

test("a candidate opens from the board by its code, with the identity hidden", async ({ page }) => {
  const { jobId, suggestedCode } = needState("jobId", "suggestedCode");
  await login(page, "recruiter");
  await page.goto(`/app/jobs/${jobId}/board`);
  await page.getByRole("group", { name: suggestedCode, exact: true }).getByRole("link", { name: suggestedCode }).click();
  await expect(page).toHaveURL(/\/app\/candidates\/\d+$/);
  const candidateId = page.url().match(/candidates\/(\d+)/)[1];
  saveState({ candidateId });
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(suggestedCode);
  await expect(page.getByText("Identity hidden")).toBeVisible();
  await expect(page.getByRole("button", { name: "Show identity" })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Breadcrumb" })).toContainText(/Ranking · \d+ of \d+/);
  // Staff get every tab, starting with Overview.
  await expect(page.getByRole("tab")).toHaveText(STAFF_TABS);
  await expect(tab(page, "Overview")).toHaveAttribute("aria-selected", "true");
  await expect(page.getByRole("region", { name: "Summary" })).toBeVisible();
});

test("the old application address redirects to the candidate page and keeps the tab", async ({ page }) => {
  const { candidateId } = needState("candidateId");
  await login(page, "recruiter");
  await page.goto(`/app/applications/${candidateId}?tab=assessment`);
  await expect(page).toHaveURL(new RegExp(`/app/candidates/${candidateId}\\?tab=assessment$`));
  await expect(tab(page, "Assessment")).toHaveAttribute("aria-selected", "true");
});

test("tabs switch with the mouse, and an unknown tab falls back to the first", async ({ page }) => {
  await login(page, "recruiter");
  await openCandidate(page);
  await tab(page, "Assessment").click();
  await expect(page).toHaveURL(/\?tab=assessment$/);
  await expect(tab(page, "Assessment")).toHaveAttribute("aria-selected", "true");
  await expect(page.getByRole("region", { name: "Rubric scores" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Evidence checked" })).toBeVisible();
  await tab(page, "Verification").click();
  await expect(page.getByRole("region", { name: "Verification" })).toBeVisible();
  await tab(page, "Overview").click();
  await expect(page).not.toHaveURL(/tab=/);
  await openCandidate(page, "?tab=nonsense");
  await expect(tab(page, "Overview")).toHaveAttribute("aria-selected", "true");
});

test("tabs switch with the arrow keys, Home and End", async ({ page }) => {
  await login(page, "recruiter");
  await openCandidate(page);
  await tab(page, "Overview").focus();
  await page.keyboard.press("ArrowRight");
  await expect(tab(page, "Assessment")).toHaveAttribute("aria-selected", "true");
  await expect(tab(page, "Assessment")).toBeFocused();
  await page.keyboard.press("ArrowRight");
  await expect(tab(page, "Verification")).toHaveAttribute("aria-selected", "true");
  await page.keyboard.press("ArrowLeft");
  await expect(tab(page, "Assessment")).toHaveAttribute("aria-selected", "true");
  await page.keyboard.press("End");
  await expect(tab(page, "Timeline")).toHaveAttribute("aria-selected", "true");
  await page.keyboard.press("ArrowRight");
  await expect(tab(page, "Overview")).toHaveAttribute("aria-selected", "true");
  // The panel belongs to its tab.
  const controls = await tab(page, "Overview").getAttribute("aria-controls");
  await expect(page.locator(`[id="${controls}"]`)).toHaveAttribute("role", "tabpanel");
});

test("J and K move to the next and the previous candidate in the ranking", async ({ page }) => {
  const { candidateId } = needState("candidateId");
  await login(page, "recruiter");
  await openCandidate(page, "?tab=assessment");
  const place = async () => {
    // The place in the ranking loads after the page; wait for it instead of reading it once.
    const crumbs = page.getByRole("navigation", { name: "Breadcrumb" });
    await expect(crumbs).toContainText(/Ranking · \d+ of \d+/);
    const text = await crumbs.innerText();
    const [, at, total] = text.match(/Ranking · (\d+) of (\d+)/);
    return [Number(at), Number(total)];
  };
  const [at, total] = await place();
  expect(total).toBeGreaterThan(1);
  // Go the way that exists, then come back.
  const forward = at < total;
  await page.keyboard.press(forward ? "j" : "k");
  await expect(page).not.toHaveURL(new RegExp(`/candidates/${candidateId}`));
  // The tab stays selected on the next candidate.
  await expect(page).toHaveURL(/\?tab=assessment$/);
  // The page fades out the old candidate first, so wait for the new place instead of reading it once.
  await expect(page.getByRole("navigation", { name: "Breadcrumb" })).toContainText(`Ranking · ${forward ? at + 1 : at - 1} of ${total}`);
  await page.keyboard.press(forward ? "k" : "j");
  await expect(page).toHaveURL(new RegExp(`/candidates/${candidateId}\\?tab=assessment$`));
  // The buttons do the same for the mouse.
  const button = page.getByRole("link", { name: forward ? "Next candidate" : "Previous candidate" });
  await button.click();
  await expect(page).not.toHaveURL(new RegExp(`/candidates/${candidateId}`));
  // Keys do nothing while typing in a field.
  await page.getByRole("tab", { name: "Notes" }).click();
  const url = page.url();
  await page.getByLabel("Add a note").fill("jk");
  expect(page.url()).toBe(url);
});

test("Show identity reveals the name and Hide identity covers it again", async ({ page }) => {
  const { suggestedCode } = needState("suggestedCode");
  await login(page, "recruiter");
  await openCandidate(page);
  const heading = page.getByRole("heading", { level: 1 });
  await expect(heading).toHaveText(suggestedCode);
  await page.getByRole("button", { name: "Show identity" }).click();
  await expect(page.getByRole("button", { name: "Hide identity" })).toBeVisible();
  await expect(heading).not.toHaveText(suggestedCode);
  await expect(page.getByText("Identity hidden")).toHaveCount(0);
  await page.getByRole("button", { name: "Hide identity" }).click();
  await expect(heading).toHaveText(suggestedCode);
  await expect(page.getByText("Identity hidden")).toBeVisible();
  // Moving to another candidate does not carry the name over.
  await page.getByRole("button", { name: "Show identity" }).click();
  await expect(page.getByRole("button", { name: "Hide identity" })).toBeVisible();
  const next = page.getByRole("link", { name: /^(Next|Previous) candidate$/ }).and(page.locator("a[href]"));
  await next.first().click();
  await expect(page.getByText("Identity hidden")).toBeVisible();
});

test("a candidate is rejected from the header with a reason, and reopened with one", async ({ page }) => {
  const { suggestedCode } = needState("suggestedCode");
  await login(page, "recruiter");
  await openCandidate(page);
  await actions(page).getByRole("button", { name: "Reject" }).click();
  const dialog = page.getByRole("dialog", { name: `Reject ${suggestedCode}` });
  await expect(dialog).toBeVisible();
  // Rejecting always asks for a reason: nothing is sent while it is empty, or when cancelled.
  await expect(dialog.getByRole("button", { name: "Reject", exact: true })).toBeDisabled();
  await dialog.getByRole("button", { name: "Cancel" }).click();
  await expect(dialog).toHaveCount(0);
  await expect(page.getByRole("heading", { level: 1 }).locator("..").getByText("Screened")).toBeVisible();

  await actions(page).getByRole("button", { name: "Reject" }).click();
  await dialog.getByRole("textbox", { name: "Reason" }).fill(REASON);
  await dialog.getByRole("button", { name: "Reject", exact: true }).click();
  await expect(dialog).toHaveCount(0);
  await expect(page.getByRole("heading", { level: 1 }).locator("..").getByText("Rejected")).toBeVisible();
  await page.reload();
  await expect(page.getByRole("heading", { level: 1 }).locator("..").getByText("Rejected")).toBeVisible();

  await actions(page).getByRole("button", { name: "Undo rejection" }).click();
  const reopen = page.getByRole("dialog", { name: `Reopen ${suggestedCode}` });
  await reopen.getByRole("textbox", { name: "Reason" }).fill("Reopened after a second look at the project.");
  await reopen.getByRole("button", { name: "Reopen" }).click();
  await expect(reopen).toHaveCount(0);
  await expect(page.getByRole("heading", { level: 1 }).locator("..").getByText("Screened")).toBeVisible();
});

test("an interviewer sees only the interviewer tabs and none of the staff tools", async ({ page }) => {
  const { jobId, candidateId } = needState("jobId", "candidateId");
  // The server only shows an interviewer the candidates in an interview stage (07 and 05 cover
  // that rule), and this group of scenarios has none. The page is what is under test here, so its
  // two application responses are stood in for.
  await login(page, "interviewer1");
  await page.route(new RegExp(`/api/applications/${candidateId}$`), (route) =>
    route.fulfill({
      json: { id: Number(candidateId), job_id: Number(jobId), candidate_id: 1, stage: "interview_scheduled", consent_given: true, created_at: null, parse_status: "parsed", parse_error: null, job_status: null, job_kind: null, queue_position: null, profile: null },
    })
  );
  await page.route(new RegExp(`/api/applications/${candidateId}/assessment$`), (route) =>
    route.fulfill({ json: { status: "done", error: null, flags: [], notes: [], dimensions: [], evidence: [] } })
  );
  await page.goto(`/app/candidates/${candidateId}`);
  await expect(page.getByRole("tablist", { name: "Candidate sections" })).toBeVisible();
  await expect(page.getByRole("tab")).toHaveText(INTERVIEWER_TABS);
  await expect(tab(page, "Assessment")).toHaveAttribute("aria-selected", "true");
  await expect(page.getByRole("button", { name: "Show identity" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Re-assess" })).toHaveCount(0);
  await expect(page.getByRole("group", { name: "Candidate actions" })).toHaveCount(0);
  await expect(page.getByRole("link", { name: /^(Next|Previous) candidate$/ })).toHaveCount(0);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(/^CV-\d{6}$/);
  // A staff tab in the address falls back to the first tab of the role.
  await page.goto(`/app/candidates/${candidateId}?tab=decision`);
  await expect(tab(page, "Assessment")).toHaveAttribute("aria-selected", "true");
  // The shortcuts for decisions do nothing for an interviewer.
  await page.keyboard.press("r");
  await expect(page.getByRole("dialog")).toHaveCount(0);
});

test("the CV tab shows the parsed claims by section and keeps the PDF behind the identity", async ({ page }) => {
  await login(page, "recruiter");
  await openCandidate(page, "?tab=cv");
  const panel = page.getByRole("tabpanel");
  const section = panel.getByRole("region", { name: /^(Education|Experience|Projects|Skills|Credentials|Links)$/ });
  await expect(section.first()).toBeVisible();
  // Claim IDs are shown in upper case, for example EXP-0.
  await expect(panel.locator("[data-claim]").first()).toContainText(/[A-Z]+-[A-Z0-9-]+/);
  await expect(panel.getByTitle("Original CV")).toHaveCount(0);
  await panel.getByRole("button", { name: "Show identity" }).click();
  await expect(panel.getByTitle("Original CV")).toBeVisible();
});

test("a note added on the Notes tab appears at the top and on the Timeline", async ({ page }) => {
  await login(page, "recruiter");
  await openCandidate(page, "?tab=notes");
  const text = `Checked the portfolio links on ${Date.now()}`;
  const box = page.getByLabel("Add a note");
  await box.fill(text);
  await page.getByRole("button", { name: "Add note" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Note added" })).toBeVisible();
  await expect(box).toHaveValue("");
  const list = page.getByRole("list", { name: "Notes, newest first" });
  await expect(list.getByRole("listitem").first()).toContainText(text);
  await tab(page, "Timeline").click();
  const timeline = page.getByRole("list", { name: "Timeline" });
  await expect(timeline.locator('[data-action="note_added"]').last()).toBeVisible();
  await expect(timeline.locator("time").first()).toHaveAttribute("title", /\d/);
});

test("the Decision tab says what is needed before a decision", async ({ page }) => {
  await login(page, "recruiter");
  await openCandidate(page, "?tab=decision");
  const panel = page.getByRole("tabpanel");
  // This candidate has not been interviewed, so there is no packet and nothing to approve yet.
  await expect(panel.getByText("The decision packet is available once the interviews are done.")).toBeVisible();
  await expect(panel.getByRole("form", { name: "Decision" })).toHaveCount(0);
});

test("the header stays in place between a long tab and a short one", async ({ playwright, baseURL }) => {
  // Playwright hides scrollbars in headless Chromium, so this test uses a browser that draws them:
  // the shift comes from the panel's scrollbar appearing on a long tab and going on a short one.
  const browser = await playwright.chromium.launch({ ignoreDefaultArgs: ["--hide-scrollbars"] });
  const context = await browser.newContext({ baseURL, viewport: { width: 1440, height: 900 }, timezoneId: "Asia/Karachi", locale: "en-GB" });
  const page = await context.newPage();
  try {
    await login(page, "recruiter");
    await openCandidate(page);
    const main = page.getByRole("main", { name: "Main content" });
    const rightEdge = async () => {
      await waitUntilSettled(page);
      return actions(page).evaluate((el) => Math.round(el.getBoundingClientRect().right));
    };
    // Overview is longer than the panel, so the panel scrolls; the Decision tab is short.
    const overview = await rightEdge();
    expect(await main.evaluate((el) => el.offsetWidth - el.clientWidth)).toBeGreaterThan(0);
    expect(await main.evaluate((el) => el.scrollHeight > el.clientHeight)).toBe(true);
    await tab(page, "Decision").click();
    await expect(page).toHaveURL(/\?tab=decision$/);
    const decision = await rightEdge();
    expect(await main.evaluate((el) => el.scrollHeight > el.clientHeight)).toBe(false);
    expect(decision).toBe(overview);
    await tab(page, "Overview").click();
    await expect(page).not.toHaveURL(/tab=/);
    expect(await rightEdge()).toBe(overview);
  } finally {
    await browser.close();
  }
});

for (const [width, height] of [
  [1440, 900],
  [390, 844],
]) {
  test(`the candidate page has no accessibility violations at ${width}px`, async ({ page }, testInfo) => {
    await page.setViewportSize({ width, height });
    await login(page, "recruiter");
    for (const name of ["overview", "assessment", "verification", "cv", "interviews", "decision", "notes", "timeline"]) {
      await openCandidate(page, name === "overview" ? "" : `?tab=${name}`);
      await expect(page.getByRole("tabpanel")).toBeVisible();
      await checkA11y(page, testInfo, `candidate-${name}-${width}`);
    }
    // With a dimension open, so the expanded evidence is checked too.
    await openCandidate(page, "?tab=assessment");
    await page.getByRole("list", { name: "Dimensions" }).getByRole("button").first().click();
    await checkA11y(page, testInfo, `candidate-assessment-open-${width}`);
  });
}

for (const width of [390, 768, 1280, 1440]) {
  test(`the candidate page does not scroll sideways at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await login(page, "recruiter");
    for (const query of ["", "?tab=assessment", "?tab=verification"]) {
      await openCandidate(page, query);
      await expect(page.getByRole("tabpanel")).toBeVisible();
      const overflow = await page.evaluate(() => ({
        page: document.documentElement.scrollWidth - window.innerWidth,
        body: document.body.scrollWidth - window.innerWidth,
        main: Math.max(...Array.from(document.querySelectorAll("main")).map((m) => m.scrollWidth - m.clientWidth)),
      }));
      expect(overflow.page, `page ${query}`).toBeLessThanOrEqual(0);
      expect(overflow.body, `body ${query}`).toBeLessThanOrEqual(0);
      expect(overflow.main, `main ${query}`).toBeLessThanOrEqual(0);
    }
    // The tab strip scrolls inside itself when it is wider than the screen.
    const strip = page.getByRole("tablist", { name: "Candidate sections" });
    const sizes = await strip.evaluate((el) => ({ scroll: el.scrollWidth, client: el.clientWidth }));
    if (width <= 768) expect(sizes.scroll).toBeGreaterThanOrEqual(sizes.client);
  });
}

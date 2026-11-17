// The pipeline board: dragging with the mouse, moving with the keyboard alone and with the
// "Move to..." menu, rejecting with a reason, cancelling, undo, a drop the server does not allow,
// /app/pipeline, accessibility and horizontal overflow.
import { expect, test } from "@playwright/test";
import { CANDIDATES, checkA11y, login, makePdf, needState, saveState, waitUntilSettled } from "./support/helpers.js";

test.describe.configure({ mode: "serial" });

// Wide enough that all six lanes are on screen, so a drag can reach any of them.
test.use({ viewport: { width: 1920, height: 1000 } });

// The same two CV profiles the fake model knows, with new addresses: two new candidates who end
// up in the Screened lane while the earlier ones are in later stages.
const NEW = {
  strong: { ...CANDIDATES.strong, email: "ayesha.board@example.com", cv: CANDIDATES.strong.cv.map((l) => l.replace("ayesha.raza@", "ayesha.board@")) },
  weak: { ...CANDIDATES.weak, email: "bilal.board@example.com", cv: CANDIDATES.weak.cv.map((l) => l.replace("bilal.khan@", "bilal.board@")) },
};

const lane = (page, name) => page.getByRole("region", { name, exact: true });
const card = (page, code) => page.getByRole("group", { name: code, exact: true });
const inLane = (page, name, code) => lane(page, name).getByRole("group", { name: code, exact: true });
const REASON = "The portfolio did not show the depth the role needs.";

// Picks a card up with the mouse and moves it over a lane. Returns a function that lets go.
async function dragTo(page, code, laneName) {
  const from = await card(page, code).boundingBox();
  const to = await lane(page, laneName).boundingBox();
  await page.mouse.move(from.x + 40, from.y + 28);
  await page.mouse.down();
  await page.mouse.move(from.x + 70, from.y + 40, { steps: 3 });
  await page.mouse.move(to.x + to.width / 2, to.y + 140, { steps: 14 });
  await expect(lane(page, laneName)).toHaveAttribute("data-state", /active|blocked/);
  // Releasing plays the drop animation (the card flies to its place or back); the board is ready
  // for the next drag only once that has ended, which on a slow runner takes a while.
  return async () => {
    await page.mouse.up();
    await waitUntilSettled(page);
  };
}

async function openBoard(page) {
  const { jobId } = needState("jobId");
  await page.goto(`/app/jobs/${jobId}/board`);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
}

test("two new candidates apply and reach the Screened lane", async ({ page }) => {
  const { jobTitle, jobId } = needState("jobTitle", "jobId");
  for (const candidate of [NEW.strong, NEW.weak]) {
    await page.goto("/careers");
    await page.getByRole("link", { name: jobTitle }).click();
    await page.getByRole("link", { name: "Apply for this role" }).click();
    await page.getByLabel("Full name").fill(candidate.name);
    await page.getByLabel("Email").fill(candidate.email);
    await page.getByLabel(/drop your cv/i).setInputFiles({
      name: `${candidate.name.replace(" ", "_")}_CV.pdf`,
      mimeType: "application/pdf",
      buffer: makePdf(candidate.cv),
    });
    await page.getByLabel(/I have read this and agree/).check();
    await page.getByRole("button", { name: "Submit application" }).click();
    await expect(page.getByRole("heading", { name: "Application received" })).toBeVisible();
  }

  await login(page, "recruiter");
  // Parse, assessment and ranking run in the background queue. Wait for both to be screened and
  // for the ranking to suggest one of them.
  await expect
    .poll(
      async () => {
        await page.goto(`/app/jobs/${jobId}/board`);
        await page.getByRole("heading", { level: 1 }).waitFor();
        const screened = lane(page, "Screened");
        const cards = await screened.getByRole("group", { name: /^CV-\d+$/ }).count();
        const suggested = await screened.getByText("Suggested", { exact: true }).count();
        return cards === 2 && suggested === 1;
      },
      { timeout: 110_000, intervals: [3_000], message: "both candidates screened and one suggested" }
    )
    .toBe(true);

  const screened = lane(page, "Screened");
  const suggested = screened.getByRole("group", { name: /^CV-\d+$/ }).filter({ hasText: "Suggested" });
  const other = screened.getByRole("group", { name: /^CV-\d+$/ }).filter({ hasNotText: "Suggested" });
  saveState({ suggestedCode: await suggested.getAttribute("aria-label"), otherCode: await other.getAttribute("aria-label") });
});

test("dragging a suggested candidate to Shortlisted moves it and shows a toast", async ({ page }) => {
  const { suggestedCode } = needState("suggestedCode");
  await login(page, "recruiter");
  await openBoard(page);
  const drop = await dragTo(page, suggestedCode, "Shortlisted");
  // While a card is dragged, the lanes it cannot go to are disabled; Interview and Decision always.
  await expect(lane(page, "Applied")).toHaveAttribute("aria-disabled", "true");
  await expect(lane(page, "Interview")).toHaveAttribute("aria-disabled", "true");
  await expect(lane(page, "Decision")).toHaveAttribute("aria-disabled", "true");
  await drop();
  await expect(inLane(page, "Shortlisted", suggestedCode)).toBeVisible();
  await expect(page.getByText(`${suggestedCode} moved from Screened to Shortlisted`)).toBeVisible();
  // The move reached the server.
  await page.reload();
  await expect(inLane(page, "Shortlisted", suggestedCode)).toBeVisible();
});

test("Undo on the toast puts the candidate back in Screened", async ({ page }) => {
  const { suggestedCode } = needState("suggestedCode");
  await login(page, "recruiter");
  await openBoard(page);
  // The candidate is in Shortlisted from the last test. Move it back with the menu, then shortlist
  // it again with the mouse and undo that at once from the toast.
  await card(page, suggestedCode).getByRole("button", { name: `Move ${suggestedCode} to...` }).click();
  await page.getByRole("menuitem", { name: "Screened" }).click();
  await expect(inLane(page, "Screened", suggestedCode)).toBeVisible();
  const drop = await dragTo(page, suggestedCode, "Shortlisted");
  await drop();
  await expect(inLane(page, "Shortlisted", suggestedCode)).toBeVisible();
  await page.getByRole("button", { name: "Undo" }).click();
  await expect(inLane(page, "Screened", suggestedCode)).toBeVisible();
  await page.reload();
  await expect(inLane(page, "Screened", suggestedCode)).toBeVisible();
});

test("a candidate can be moved with the keyboard alone", async ({ page }) => {
  const { suggestedCode } = needState("suggestedCode");
  await login(page, "recruiter");
  await openBoard(page);
  await card(page, suggestedCode).focus();
  await page.keyboard.press("Space");
  // The card is picked up and over its own lane before the first arrow key counts.
  await expect(lane(page, "Screened")).toHaveAttribute("data-state", "source");
  // The library measures the lanes just after the pickup; a key pressed before that is dropped, as it
  // would be for a person who presses at once, so the test lets the pickup settle first.
  await page.waitForTimeout(400);
  await page.keyboard.press("ArrowRight");
  await expect(lane(page, "Shortlisted")).toHaveAttribute("data-state", "active");
  await page.keyboard.press("Space");
  await expect(inLane(page, "Shortlisted", suggestedCode)).toBeVisible();
  // Focus returns to the card in its new lane.
  await expect(inLane(page, "Shortlisted", suggestedCode)).toBeFocused();
  await page.reload();
  await expect(inLane(page, "Shortlisted", suggestedCode)).toBeVisible();
});

test("an arrow key pressed at once after the pickup still moves the target", async ({ page }) => {
  const { suggestedCode } = needState("suggestedCode");
  await login(page, "recruiter");
  await openBoard(page);
  await inLane(page, "Shortlisted", suggestedCode).focus();
  // No wait between the two keys: the arrow arrives before the lanes are measured and is queued.
  await page.keyboard.press("Space");
  await page.keyboard.press("ArrowLeft");
  await expect(lane(page, "Screened")).toHaveAttribute("data-state", "active");
  await page.keyboard.press("Escape");
  await expect(inLane(page, "Shortlisted", suggestedCode)).toBeVisible();
});

test("the Move to menu moves a candidate with the same rules", async ({ page }) => {
  const { suggestedCode } = needState("suggestedCode");
  await login(page, "recruiter");
  await openBoard(page);
  await card(page, suggestedCode).getByRole("button", { name: `Move ${suggestedCode} to...` }).click();
  const menu = page.getByRole("menu", { name: `Move ${suggestedCode} to` });
  // From Shortlisted the only way is back to Screened; the other lanes are listed but disabled.
  await expect(menu.getByRole("menuitem", { name: "Screened" })).toBeEnabled();
  await expect(menu.getByRole("menuitem", { name: "Rejected" })).toHaveAttribute("aria-disabled", "true");
  await expect(menu.getByRole("menuitem", { name: "Interview" })).toHaveCount(0);
  await expect(menu.getByRole("menuitem", { name: "Decision" })).toHaveCount(0);
  await menu.getByRole("menuitem", { name: "Screened" }).click();
  await expect(inLane(page, "Screened", suggestedCode)).toBeVisible();
  await page.reload();
  await expect(inLane(page, "Screened", suggestedCode)).toBeVisible();
});

test("rejecting needs a reason, and Undo reopens the candidate with a reason", async ({ page }) => {
  const { otherCode } = needState("otherCode");
  await login(page, "recruiter");
  await openBoard(page);
  await (await dragTo(page, otherCode, "Rejected"))();
  const dialog = page.getByRole("dialog", { name: `Reject ${otherCode}` });
  await expect(dialog).toBeVisible();
  // Nothing has moved or been sent yet, and an empty reason cannot be confirmed.
  await expect(inLane(page, "Screened", otherCode)).toBeVisible();
  await expect(dialog.getByRole("button", { name: "Reject", exact: true })).toBeDisabled();
  await dialog.getByRole("textbox", { name: "Reason" }).fill(REASON);
  await dialog.getByRole("button", { name: "Reject", exact: true }).click();
  await expect(dialog).toHaveCount(0);
  await expect(inLane(page, "Rejected", otherCode)).toBeVisible();
  await page.reload();
  await expect(inLane(page, "Rejected", otherCode)).toBeVisible();

  // Take it back from the menu: reopening a rejection always asks for a reason.
  await card(page, otherCode).getByRole("button", { name: `Move ${otherCode} to...` }).click();
  await page.getByRole("menuitem", { name: "Screened" }).click();
  const reopen = page.getByRole("dialog", { name: `Reopen ${otherCode}` });
  await reopen.getByRole("textbox", { name: "Reason" }).fill("Reopened after a second look at the project.");
  await reopen.getByRole("button", { name: "Reopen" }).click();
  await expect(inLane(page, "Screened", otherCode)).toBeVisible();
});

test("the Undo on the toast of a rejection asks for the reason again", async ({ page }) => {
  const { otherCode } = needState("otherCode");
  await login(page, "recruiter");
  await openBoard(page);
  await (await dragTo(page, otherCode, "Rejected"))();
  const dialog = page.getByRole("dialog", { name: `Reject ${otherCode}` });
  await dialog.getByRole("textbox", { name: "Reason" }).fill(REASON);
  await dialog.getByRole("button", { name: "Reject", exact: true }).click();
  await expect(inLane(page, "Rejected", otherCode)).toBeVisible();
  await page.getByRole("button", { name: "Undo" }).click();
  const reopen = page.getByRole("dialog", { name: `Reopen ${otherCode}` });
  await reopen.getByRole("textbox", { name: "Reason" }).fill("Undoing the rejection, it was a mistake.");
  await reopen.getByRole("button", { name: "Reopen" }).click();
  await expect(inLane(page, "Screened", otherCode)).toBeVisible();
  await page.reload();
  await expect(inLane(page, "Screened", otherCode)).toBeVisible();
});

test("cancelling the reject dialog leaves the candidate where it was", async ({ page }) => {
  const { otherCode } = needState("otherCode");
  await login(page, "recruiter");
  await openBoard(page);
  await (await dragTo(page, otherCode, "Rejected"))();
  const dialog = page.getByRole("dialog", { name: `Reject ${otherCode}` });
  await dialog.getByRole("button", { name: "Cancel" }).click();
  await expect(dialog).toHaveCount(0);
  await expect(inLane(page, "Screened", otherCode)).toBeVisible();
  await page.reload();
  await expect(inLane(page, "Screened", otherCode)).toBeVisible();
});

test("a drop the server does not allow does nothing", async ({ page }) => {
  const { suggestedCode } = needState("suggestedCode");
  await login(page, "recruiter");
  await openBoard(page);
  for (const name of ["Interview", "Decision", "Applied"]) {
    const drop = await dragTo(page, suggestedCode, name);
    await expect(lane(page, name)).toHaveAttribute("aria-disabled", "true");
    await drop();
    await expect(inLane(page, "Screened", suggestedCode)).toBeVisible();
  }
  await expect(page.getByText(/ moved from /)).toHaveCount(0);
  await page.reload();
  await expect(inLane(page, "Screened", suggestedCode)).toBeVisible();
});

// Picks a card up with the mouse and holds it, without choosing a lane yet.
async function pickUp(page, code) {
  const from = await card(page, code).boundingBox();
  await page.mouse.move(from.x + 40, from.y + 28);
  await page.mouse.down();
  await page.mouse.move(from.x + 70, from.y + 40, { steps: 3 });
}

// Moves the held card over a lane.
async function hoverLane(page, laneName) {
  const to = await lane(page, laneName).boundingBox();
  await page.mouse.move(to.x + to.width / 2, to.y + 140, { steps: 14 });
}

async function moveWithMenu(page, code, laneName) {
  await card(page, code).getByRole("button", { name: `Move ${code} to...` }).click();
  await page.getByRole("menuitem", { name: laneName, exact: true }).click();
  await expect(inLane(page, laneName, code)).toBeVisible();
}

test("while a Shortlisted card is dragged, every lane shows its state and the chip follows the pointer", async ({ page }) => {
  const { suggestedCode } = needState("suggestedCode");
  await login(page, "recruiter");
  await openBoard(page);
  await moveWithMenu(page, suggestedCode, "Shortlisted");
  await pickUp(page, suggestedCode);
  // The card in the air is under the pointer (it was once drawn away from it and clipped by the panel).
  const flying = await page.locator('[data-card-id][aria-hidden="true"]').boundingBox();
  const pointer = await card(page, suggestedCode).boundingBox();
  expect(flying.x).toBeLessThan(pointer.x + 70);
  expect(flying.x + flying.width).toBeGreaterThan(pointer.x + 70);
  expect(flying.y).toBeLessThan(pointer.y + 40);
  expect(flying.y + flying.height).toBeGreaterThan(pointer.y + 40);
  const chip = page.getByTestId("move-chip");

  // Over no lane yet: the allowed lane is marked, the blocked ones say why, the source holds a slot.
  await expect(lane(page, "Screened")).toHaveAttribute("data-state", "allowed");
  await expect(lane(page, "Screened")).toContainText("Drop here to move");
  for (const name of ["Rejected", "Applied", "Interview", "Decision"]) {
    await expect(lane(page, name)).toHaveAttribute("data-state", "blocked");
    await expect(lane(page, name)).toContainText("Not allowed from Shortlisted");
    await expect(lane(page, name)).toHaveCSS("opacity", "0.45");
  }
  await expect(lane(page, "Shortlisted")).toHaveAttribute("data-state", "source");
  await expect(inLane(page, "Shortlisted", suggestedCode)).toContainText("From Shortlisted");
  await expect(page.locator("html")).toHaveClass(/board-dragging/);

  // Hovering the allowed lane makes it active, and the chip names both lanes.
  await hoverLane(page, "Screened");
  await expect(lane(page, "Screened")).toHaveAttribute("data-state", "active");
  await expect(lane(page, "Screened")).toContainText("Release to move to Screened");
  await expect(lane(page, "Screened")).toHaveCSS("border-top-style", "solid");
  await expect(chip).toContainText("Shortlisted");
  await expect(chip).toContainText("Screened");
  await expect(chip.locator("svg")).toHaveCount(1);

  // Hovering a blocked lane changes the chip, and the lane stays blocked.
  for (const name of ["Rejected", "Applied"]) {
    await hoverLane(page, name);
    await expect(lane(page, name)).toHaveAttribute("data-state", "blocked");
    await expect(chip).toHaveText(`Can't move to ${name}`);
  }

  // Drop on the allowed lane: the toast names both lanes and the card is in view in its new lane.
  await hoverLane(page, "Screened");
  await page.mouse.up();
  await expect(page.getByText(`${suggestedCode} moved from Shortlisted to Screened`)).toBeVisible();
  await expect(inLane(page, "Screened", suggestedCode)).toBeInViewport();
  await expect(inLane(page, "Screened", suggestedCode)).toHaveAttribute("data-flash", "true");
  await expect(inLane(page, "Screened", suggestedCode)).not.toHaveAttribute("data-flash", /./, { timeout: 5_000 });
  await expect(lane(page, "Screened")).toHaveAttribute("data-state", "idle");
});

// Records every text the live region gets, in order, so a later text that replaces an earlier one
// before it is read cannot go unseen.
async function recordAnnouncements(page) {
  await page.evaluate(() => {
    window.__announcements = [];
    const region = document.querySelector('[id^="DndLiveRegion"]');
    new MutationObserver(() => {
      const text = region.textContent;
      const all = window.__announcements;
      if (text && all[all.length - 1] !== text) all.push(text);
    }).observe(region, { childList: true, characterData: true, subtree: true });
  });
}
const announced = (page) => page.evaluate(() => window.__announcements);

test("a keyboard move shows the same lane states and announces both lanes, in order", async ({ page }) => {
  const { suggestedCode } = needState("suggestedCode");
  await login(page, "recruiter");
  await openBoard(page);
  // A slow machine is where the pickup used to be overwritten, so the page runs at a quarter speed.
  const cdp = await page.context().newCDPSession(page);
  await cdp.send("Emulation.setCPUThrottlingRate", { rate: 4 });
  await recordAnnouncements(page);
  await card(page, suggestedCode).focus();
  await page.keyboard.press("Space");
  // The card has not moved: it is over its own lane, which holds the placeholder, and nothing else is said.
  await expect.poll(() => announced(page)).toEqual([`Picked up ${suggestedCode} from Screened`]);
  await expect(lane(page, "Screened")).toHaveAttribute("data-state", "source");
  await expect(inLane(page, "Screened", suggestedCode)).toContainText("From Screened");
  await page.waitForTimeout(1000);
  expect(await announced(page)).toEqual([`Picked up ${suggestedCode} from Screened`]);

  // The first arrow goes to the neighbour, then on to a lane the card cannot go to.
  await page.keyboard.press("ArrowRight");
  await expect.poll(() => announced(page)).toHaveLength(2);
  await expect(lane(page, "Shortlisted")).toHaveAttribute("data-state", "active");
  await page.keyboard.press("ArrowRight");
  await expect.poll(() => announced(page)).toHaveLength(3);
  await expect(lane(page, "Rejected")).toHaveAttribute("data-state", "active");
  await page.keyboard.press("ArrowRight");
  await expect.poll(() => announced(page)).toHaveLength(4);
  await expect(lane(page, "Interview")).toHaveAttribute("data-state", "blocked");
  await expect(lane(page, "Interview")).toContainText("Not allowed from Screened");
  await page.keyboard.press("Escape");
  await expect.poll(() => announced(page)).toHaveLength(5);
  expect(await announced(page)).toEqual([
    `Picked up ${suggestedCode} from Screened`,
    "Over Shortlisted, allowed",
    "Over Rejected, allowed",
    "Over Interview, not allowed from Screened",
    `Move cancelled, ${suggestedCode} stays in Screened`,
  ]);
  await expect(inLane(page, "Screened", suggestedCode)).toBeVisible();
  await cdp.send("Emulation.setCPUThrottlingRate", { rate: 1 });
  // The Move to menu marks the same states.
  await card(page, suggestedCode).getByRole("button", { name: `Move ${suggestedCode} to...` }).click();
  const menu = page.getByRole("menu", { name: `Move ${suggestedCode} to` });
  await expect(menu.getByRole("menuitem", { name: "Shortlisted" })).toHaveAttribute("data-state", "allowed");
  await expect(menu.getByRole("menuitem", { name: "Applied" })).toHaveAttribute("data-state", "blocked");
  await expect(menu.getByRole("menuitem", { name: "Applied" })).toHaveAccessibleDescription("Not allowed from Screened");
  await page.keyboard.press("Escape");
});

test("at 1440px the scroll buttons appear and reveal the Decision lane", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await login(page, "recruiter");
  await openBoard(page);
  const right = page.getByRole("button", { name: "Scroll lanes right" });
  const left = page.getByRole("button", { name: "Scroll lanes left" });
  await expect(right).toBeVisible();
  await expect(left).toHaveCount(0);
  await expect(lane(page, "Decision")).not.toBeInViewport({ ratio: 0.9 });
  await expect(async () => {
    if (await right.count()) await right.click();
    await expect(lane(page, "Decision")).toBeInViewport({ ratio: 0.9, timeout: 1_000 });
  }).toPass({ timeout: 15_000 });
  await expect(left).toBeVisible();
  await expect(right).toHaveCount(0);
  await left.click();
  await expect(right).toBeVisible({ timeout: 10_000 });
});

// A browser window loses height to tabs and bars, so the sidebar is checked at the page heights
// people really have. Below 860px it may scroll (thin scrollbar); 1366x768 is shown for that case.
for (const [width, height] of [
  [1920, 930],
  [1440, 860],
]) {
  test(`the sidebar needs no scrollbar at ${width}x${height}`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await login(page, "admin");
    await page.goto("/app");
    const aside = page.locator("aside").first();
    const sizes = await aside.evaluate((el) => ({ scroll: el.scrollHeight, client: el.clientHeight }));
    expect(sizes.scroll).toBeLessThanOrEqual(sizes.client);
    // The user card stays at the bottom of the panel.
    const card = await aside.locator("> div").last().boundingBox();
    const panel = await aside.boundingBox();
    expect(panel.y + panel.height - (card.y + card.height)).toBeLessThan(24);
  });
}

test("the sidebar at 1366x768 keeps the user card reachable and may scroll", async ({ page }) => {
  await page.setViewportSize({ width: 1366, height: 768 });
  await login(page, "admin");
  await page.goto("/app");
  const aside = page.locator("aside").first();
  await expect(aside.getByRole("button", { name: "Sign out" })).toBeAttached();
  await aside.getByRole("button", { name: "Sign out" }).scrollIntoViewIfNeeded();
  await expect(aside.getByRole("button", { name: "Sign out" })).toBeInViewport();
});

test("the board has no accessibility violations while a card is being dragged", async ({ page }, testInfo) => {
  const { suggestedCode } = needState("suggestedCode");
  await page.setViewportSize({ width: 1440, height: 900 });
  await login(page, "recruiter");
  await openBoard(page);
  await pickUp(page, suggestedCode);
  await expect(page.locator("html")).toHaveClass(/board-dragging/);
  await checkA11y(page, testInfo, "board-dragging");
  await page.mouse.up();
});

test("/app/pipeline opens the board of the latest open job and the sidebar marks it", async ({ page }) => {
  const { jobId } = needState("jobId");
  await login(page, "recruiter");
  await page.goto("/app/pipeline");
  await expect(page).toHaveURL(new RegExp(`/app/jobs/${jobId}/board$`));
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  const nav = page.getByRole("navigation", { name: "Workspace" });
  await expect(nav.getByRole("link", { name: "Pipeline board" })).toHaveAttribute("aria-current", "page");
  await expect(nav.getByRole("link", { name: "Jobs" })).not.toHaveAttribute("aria-current", "page");
  await expect(page.getByRole("combobox", { name: "Job" })).toHaveValue(String(jobId));
});

test("/app/pipeline shows an empty state with a New job button when no job is open", async ({ page }) => {
  await login(page, "recruiter");
  await page.route("**/api/jobs", (route) =>
    route.request().method() === "GET" ? route.fulfill({ contentType: "application/json", body: "[]" }) : route.continue()
  );
  await page.goto("/app/pipeline");
  await expect(page.getByRole("heading", { name: "No open jobs" })).toBeVisible();
  await expect(page).toHaveURL(/\/app\/pipeline$/);
  await expect(page.getByRole("link", { name: "New job" })).toHaveAttribute("href", "/app/jobs/new");
});

for (const [width, height] of [
  [1440, 900],
  [390, 844],
]) {
  test(`the board has no accessibility violations at ${width}px`, async ({ page }, testInfo) => {
    await page.setViewportSize({ width, height });
    await login(page, "recruiter");
    await openBoard(page);
    await expect(page.getByRole("group", { name: /^CV-\d+$/ }).first()).toBeVisible();
    await checkA11y(page, testInfo, `board-${width}`);
  });
}

for (const width of [390, 768, 1280, 1440]) {
  test(`the page does not scroll sideways at ${width}px; the lanes scroll inside their own container`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await login(page, "recruiter");
    await openBoard(page);
    await expect(page.getByRole("group", { name: /^CV-\d+$/ }).first()).toBeVisible();
    const overflow = await page.evaluate(() => ({
      page: document.documentElement.scrollWidth - window.innerWidth,
      body: document.body.scrollWidth - window.innerWidth,
      main: Math.max(...Array.from(document.querySelectorAll("main")).map((m) => m.scrollWidth - m.clientWidth)),
    }));
    expect(overflow.page).toBeLessThanOrEqual(0);
    expect(overflow.body).toBeLessThanOrEqual(0);
    expect(overflow.main).toBeLessThanOrEqual(0);
    const lanes = page.getByRole("region", { name: "Pipeline lanes" });
    const sizes = await lanes.evaluate((el) => ({ scroll: el.scrollWidth, client: el.clientWidth }));
    // Six lanes of at least 232px do not fit in a phone or a tablet, so the container scrolls.
    if (width <= 768) expect(sizes.scroll).toBeGreaterThan(sizes.client);
  });
}

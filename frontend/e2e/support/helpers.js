// Shared helpers for the end-to-end scenarios.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import AxeBuilder from "@axe-core/playwright";
import { expect } from "@playwright/test";

const here = path.dirname(fileURLToPath(import.meta.url));
export const USERS = JSON.parse(fs.readFileSync(path.join(here, "..", "users.json"), "utf-8"));
const STACK_DIR = process.env.E2E_DIR || path.join(here, "..", ".stack");
const STATE_FILE = path.join(STACK_DIR, "state.json");

// ---------- state shared by the scenario files (they run in order, one at a time) ----------
export function readState() {
  try {
    return JSON.parse(fs.readFileSync(STATE_FILE, "utf-8"));
  } catch {
    return {};
  }
}

export function saveState(values) {
  const next = { ...readState(), ...values };
  fs.mkdirSync(STACK_DIR, { recursive: true });
  fs.writeFileSync(STATE_FILE, JSON.stringify(next, null, 2));
  return next;
}

export function needState(...keys) {
  const state = readState();
  const missing = keys.filter((key) => state[key] === undefined);
  if (missing.length) {
    throw new Error(`An earlier scenario did not record: ${missing.join(", ")}`);
  }
  return state;
}

// ---------- accounts ----------
export async function login(page, who) {
  const user = USERS[who];
  await page.goto("/login");
  // The page holds the sign-in and request access forms side by side; the role query only sees
  // the one that is showing.
  await page.getByRole("textbox", { name: "Work email" }).fill(user.email);
  await page.locator('input[autocomplete="current-password"]').fill(user.password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/app/);
  // The address changes at once, but the sign-in screen stays while it fades out and only then is
  // the workspace mounted. Wait for the workspace itself, so that what follows (a heading check, an
  // axe run) reads the workspace and not the screen that is leaving.
  await expect(page.locator(".auth-card")).toHaveCount(0);
  await expect(page.getByRole("main", { name: "Main content" })).toBeVisible();
  return user;
}

export async function logout(page) {
  await page.getByRole("button", { name: /log out|sign out/i }).click();
  await expect(page).toHaveURL(/\/login/);
}

// ---------- accessibility ----------
// Waits until the page is visually settled: the fonts are loaded, no animation or transition that
// ends is running, pending or paused (a loading pulse, which repeats, does not count), and nothing
// was added to or removed from the page in two checks in a row. A screen that leaves is followed
// by the next one, and a lazily loaded page mounts after its chunk arrives, so a single moment
// without animations is not enough. Fails, naming what still moves, if the page has not settled
// within the limit.
export async function waitUntilSettled(page, limitMs = 15_000) {
  const moving = await page.evaluate(async (limit) => {
    await document.fonts.ready;
    const frame = () => new Promise((resolve) => requestAnimationFrame(() => resolve(undefined)));
    const busy = () =>
      document
        .getAnimations()
        .filter((a) => a.effect?.getComputedTiming().iterations !== Infinity)
        .filter((a) => a.pending || a.playState === "running" || a.playState === "paused");
    let changed = false;
    const observer = new MutationObserver(() => (changed = true));
    observer.observe(document.body, { childList: true, subtree: true });
    const deadline = performance.now() + limit;
    let quiet = 0;
    let running = busy();
    while (performance.now() < deadline) {
      await frame();
      await frame();
      running = busy();
      quiet = running.length === 0 && !changed ? quiet + 1 : 0;
      changed = false;
      if (quiet >= 2) break;
      if (running.length) {
        const left = Math.max(0, deadline - performance.now());
        await Promise.race([
          Promise.all(running.map((a) => a.finished.catch(() => undefined))),
          new Promise((resolve) => setTimeout(resolve, left)),
        ]);
      }
    }
    observer.disconnect();
    if (quiet >= 2) return [];
    return running.map((a) => {
      const el = a.effect?.target;
      const what = el ? `${el.tagName.toLowerCase()}${el.id ? `#${el.id}` : ""}.${[...el.classList].slice(0, 3).join(".")}` : "?";
      return `${what} ${a.animationName || a.transitionProperty || "animation"} ${a.playState}${a.pending ? " (pending)" : ""}`;
    });
  }, limitMs);
  expect(moving, "the page was still moving when axe was due to run").toEqual([]);
  // Two more frames, so the last style changes are painted before axe reads the colours.
  await page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(() => resolve(undefined)))));
}

// Fails on serious or critical violations of WCAG 2.1 A and AA. Every violation, whatever its
// impact, is attached to the report and written to .stack/axe/<page>.json.
export async function checkA11y(page, testInfo, name) {
  // axe reads the colours elements have at that moment; a page fading in, or a link easing its
  // colour, would give the contrast of a frame rather than of the page.
  await waitUntilSettled(page);
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
    .analyze();
  const blocking = results.violations.filter((v) => ["serious", "critical"].includes(v.impact));
  const report = JSON.stringify(results.violations, null, 2);
  await testInfo.attach(`axe-${name}.json`, { body: report, contentType: "application/json" });
  // Also kept beside the server logs, so every page's findings can be read after a run.
  fs.mkdirSync(path.join(STACK_DIR, "axe"), { recursive: true });
  fs.writeFileSync(path.join(STACK_DIR, "axe", `${name}.json`), report);
  const summary = blocking
    .map((v) => `${v.impact} ${v.id}: ${v.help}\n  ${v.nodes.map((n) => n.target.join(" ")).join("\n  ")}`)
    .join("\n");
  expect(blocking, `Accessibility violations on ${name}:\n${summary}`).toEqual([]);
}

// ---------- a CV as a real PDF ----------
// A one-page PDF with the lines in Helvetica: selectable text, which the backend's pdfplumber
// reads like any CV.
export function makePdf(lines) {
  const escape = (text) => text.replace(/\\/g, "\\\\").replace(/\(/g, "\\(").replace(/\)/g, "\\)");
  const body = ["BT", "/F1 11 Tf", "14 TL", "56 780 Td"];
  for (const line of lines) body.push(`(${escape(line)}) Tj`, "T*");
  body.push("ET");
  const stream = body.join("\n");
  const objects = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
    `<< /Length ${Buffer.byteLength(stream, "latin1")} >>\nstream\n${stream}\nendstream`,
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
  ];
  let pdf = "%PDF-1.4\n";
  const offsets = [];
  objects.forEach((object, i) => {
    offsets.push(Buffer.byteLength(pdf, "latin1"));
    pdf += `${i + 1} 0 obj\n${object}\nendobj\n`;
  });
  const xref = Buffer.byteLength(pdf, "latin1");
  pdf += `xref\n0 ${objects.length + 1}\n0000000000 65535 f \n`;
  for (const offset of offsets) pdf += `${String(offset).padStart(10, "0")} 00000 n \n`;
  pdf += `trailer\n<< /Size ${objects.length + 1} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`;
  return Buffer.from(pdf, "latin1");
}

// ---------- the two candidates (their profiles are fixtures of the fake model server) ----------
export const CANDIDATES = {
  strong: {
    name: "Ayesha Raza",
    email: "ayesha.raza@example.com",
    cv: [
      "Ayesha Raza",
      "ayesha.raza@example.com",
      "Senior Backend Engineer, Northwind Pay, Jan 2020 to Present",
      "Built the payments platform in Python with FastAPI and PostgreSQL, deployed with Docker.",
      "Backend Engineer, Blue Harbor, Jul 2018 to Dec 2019",
      "Project: Ledger API, an open source REST API in Python with tests.",
      "BS Software Engineering, City Engineering College, 2014 to 2018",
      "Skills: Python, FastAPI, PostgreSQL, Docker, Git",
    ],
  },
  weak: {
    name: "Bilal Khan",
    email: "bilal.khan@example.com",
    cv: [
      "Bilal Khan",
      "bilal.khan@example.com",
      "BS Computer Science, Valley Institute, 2021 to 2025",
      "Project: Notes app, a small notes app made in a course.",
      "Skills: Python, Excel",
    ],
  },
};

// Poll a check until it passes (the queue works in the background).
export async function eventually(fn, { timeout = 60_000, interval = 1_000, message } = {}) {
  await expect.poll(fn, { timeout, intervals: [interval], message }).toBeTruthy();
}

// A call to the API as the logged-in user of the page, with the CSRF header the app sends.
export async function apiPost(page, path, data = {}) {
  const cookies = await page.context().cookies();
  const csrf = cookies.find((c) => c.name === "cvere_csrf")?.value ?? "";
  return page.request.post(`/api${path}`, {
    data,
    headers: { "X-CSRF-Token": decodeURIComponent(csrf) },
  });
}

// ---------- layout ----------
// The page itself never scrolls sideways: wide tables and lanes scroll inside their own container.
export async function expectNoSideScroll(page, where = "") {
  const overflow = await page.evaluate(() => ({
    page: document.documentElement.scrollWidth - window.innerWidth,
    body: document.body.scrollWidth - window.innerWidth,
    main: Math.max(0, ...Array.from(document.querySelectorAll("main")).map((m) => m.scrollWidth - m.clientWidth)),
  }));
  expect(overflow.page, `page ${where}`).toBeLessThanOrEqual(0);
  expect(overflow.body, `body ${where}`).toBeLessThanOrEqual(0);
  expect(overflow.main, `main ${where}`).toBeLessThanOrEqual(0);
}

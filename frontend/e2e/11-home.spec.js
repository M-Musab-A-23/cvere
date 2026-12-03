// The home page: headline, the 3D hero and pinned story with their performance fallbacks, and the
// page transitions between routes.
import { expect, test } from "@playwright/test";
import { waitUntilSettled } from "./support/helpers.js";

const SOFTWARE_GL = { args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] };

// Software WebGL, so the 3D scene can start in a headless browser with no GPU.
test.use({ launchOptions: SOFTWARE_GL });

/** Records the URLs of the 3D chunk when the page asks for it. */
function watchSceneChunk(page) {
  const urls = [];
  page.on("request", (r) => /SceneCanvas/.test(r.url()) && urls.push(r.url()));
  return urls;
}

async function headlineLines(page) {
  return page.evaluate(() => {
    const h1 = document.querySelector("h1");
    return Math.round(h1.getBoundingClientRect().height / parseFloat(getComputedStyle(h1).lineHeight));
  });
}

test.describe("headline", () => {
  for (const [name, width, height] of [
    ["wide desktop", 1440, 900],
    ["desktop", 1280, 800],
    ["small desktop", 1024, 768],
    ["tablet landscape", 1180, 820],
    ["tablet portrait", 820, 1100],
    ["small tablet", 768, 1024],
  ]) {
    test(`fits in two lines on ${name} (${width}px) with no sideways scroll`, async ({ page }) => {
      await page.setViewportSize({ width, height });
      await page.goto("/");
      await expect(page.getByRole("heading", { level: 1 })).toHaveText("Hire on evidence, not on keywords.");
      expect(await headlineLines(page)).toBe(2);
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
    });
  }
});

test.describe("hero spacing", () => {
  for (const [width, height] of [
    [1280, 720],
    [1366, 768],
    [1440, 900],
    [1920, 1080],
  ]) {
    test(`the space under the nav and the space above the window's bottom match at ${width}x${height}`, async ({ page }) => {
      await page.setViewportSize({ width, height });
      await page.goto("/");
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      // Measure a settled page: the fonts are loaded, and the enter animation (blocks rising 16px,
      // one after another) and every other animation have finished. Mid-animation the blocks sit
      // up to 16px off their place.
      await page.evaluate(async () => {
        await document.fonts.ready;
        await Promise.all(document.getAnimations().filter((a) => a.effect?.getComputedTiming().iterations !== Infinity).map((a) => a.finished.catch(() => {})));
      });
      const gaps = await page.evaluate(() => {
        const nav = document.querySelector("header").getBoundingClientRect();
        const content = document.querySelector("[data-hero-content]").getBoundingClientRect();
        return { above: content.top - nav.bottom, below: window.innerHeight - content.bottom };
      });
      expect(gaps.above).toBeGreaterThan(0);
      expect(Math.abs(gaps.above - gaps.below), JSON.stringify(gaps)).toBeLessThanOrEqual(8);
      expect(await headlineLines(page)).toBe(2);
    });
  }
});

test.describe("3D scene on a capable desktop", () => {
  test.use({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 3 });

  // These tests are about a capable machine. The CI runners of a private repository have two
  // cores, which the app (correctly) treats as low-end, so say what the machine is instead of
  // depending on the host. The low-end fallback has its own test below.
  test.beforeEach(async ({ page }) => {
    await page.addInitScript(() => {
      Object.defineProperty(navigator, "hardwareConcurrency", { configurable: true, value: 8 });
      Object.defineProperty(navigator, "deviceMemory", { configurable: true, value: 8 });
    });
  });

  test("loads after first paint in its own chunk, caps the pixel ratio and stops when hidden", async ({ page }) => {
    const chunk = watchSceneChunk(page);
    await page.goto("/");
    const hero = page.locator("[data-pixel-ratio]").first();
    await expect(hero).toBeAttached({ timeout: 20_000 });
    test.skip(!(await page.locator("canvas").count()), "this browser could not create a WebGL context");
    expect(chunk.length).toBeGreaterThan(0);
    // The device reports a pixel ratio of 3; the scene renders at no more than 1.5.
    expect(Number(await hero.getAttribute("data-pixel-ratio"))).toBeLessThanOrEqual(1.5);
    await expect(hero).toHaveAttribute("data-rendering", "true");

    // Off screen: the loop stops.
    await page.locator("#how-it-works").scrollIntoViewIfNeeded();
    await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
    await expect(hero).toHaveAttribute("data-rendering", "false");
    await page.evaluate(() => window.scrollTo(0, 0));
    await expect(hero).toHaveAttribute("data-rendering", "true");

    // Hidden tab: the loop stops, and it resumes on return.
    await page.evaluate(() => {
      Object.defineProperty(document, "hidden", { configurable: true, get: () => true });
      document.dispatchEvent(new Event("visibilitychange"));
    });
    await expect(hero).toHaveAttribute("data-rendering", "false");
    await page.evaluate(() => {
      Object.defineProperty(document, "hidden", { configurable: true, get: () => false });
      document.dispatchEvent(new Event("visibilitychange"));
    });
    await expect(hero).toHaveAttribute("data-rendering", "true");
  });

  for (const [width, height] of [
    [1280, 800],
    [1440, 900],
    [1920, 1080],
  ]) {
    test(`the hero scene is never cut by its canvas edge at ${width}px`, async ({ page }) => {
      await page.setViewportSize({ width, height });
      await page.goto("/");
      const holder = page.locator("[data-pixel-ratio]").first();
      await expect(holder).toHaveAttribute("data-fit", /ok|clipped/, { timeout: 30_000 });
      // The scene's own check, over the hero pose at the extremes of the float and the parallax.
      await expect(holder).toHaveAttribute("data-fit", "ok");
      // And a direct look: every card, label and marker lies inside the canvas box.
      const box = await holder.boundingBox();
      const rects = await holder.evaluate((el) =>
        [...el.querySelectorAll("[data-scene-el]")]
          .filter((n) => getComputedStyle(n).display !== "none" && Number(getComputedStyle(n).opacity) > 0.05)
          .map((n) => {
            const r = n.getBoundingClientRect();
            return { id: n.dataset.sceneEl, left: r.left, top: r.top, right: r.right, bottom: r.bottom };
          })
      );
      expect(rects.length).toBeGreaterThan(3);
      for (const r of rects) {
        expect(r.left, r.id).toBeGreaterThanOrEqual(box.x);
        expect(r.right, r.id).toBeLessThanOrEqual(box.x + box.width);
        expect(r.top, r.id).toBeGreaterThanOrEqual(box.y);
        expect(r.bottom, r.id).toBeLessThanOrEqual(box.y + box.height);
      }
      // The canvas bleeds past its column without making the page scroll sideways.
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
      expect(await headlineLines(page)).toBe(2);
    });
  }

  test("the camera drifts with the pointer", async ({ page }) => {
    await page.goto("/");
    const card = page.locator('[data-scene-el="claim0"]').first();
    await expect(card).toBeAttached({ timeout: 30_000 });
    await page.mouse.move(100, 100);
    await page.waitForTimeout(1200);
    const a = await card.boundingBox();
    await page.mouse.move(1300, 800);
    await page.waitForTimeout(1200);
    const b = await card.boundingBox();
    expect(Math.abs(a.x - b.x) + Math.abs(a.y - b.y)).toBeGreaterThan(2);
  });

  test("the claim cards do not overlap each other in any of the six poses", async ({ page }) => {
    await page.goto("/");
    const steps = page.getByRole("list", { name: "Steps" }).getByRole("button");
    await expect(page.locator("[data-scroll-story] [data-fit]")).toHaveAttribute("data-fit", "ok", { timeout: 30_000 });
    for (let i = 0; i < 6; i++) {
      await steps.nth(i).click();
      await expect(steps.nth(i)).toHaveAttribute("aria-current", "step", { timeout: 10_000 });
      await page.waitForTimeout(1500); // let the scene settle into the pose
      const rects = await page.locator("[data-scroll-story]").evaluate((root) =>
        [...root.querySelectorAll('[data-scene-el^="claim"]')]
          .filter((n) => getComputedStyle(n).display !== "none" && Number(getComputedStyle(n).opacity) > 0.5)
          .map((n) => {
            const r = n.getBoundingClientRect();
            return { id: n.dataset.sceneEl, left: r.left, top: r.top, right: r.right, bottom: r.bottom };
          })
      );
      for (let a = 0; a < rects.length; a++) {
        for (let b = a + 1; b < rects.length; b++) {
          const x = Math.min(rects[a].right, rects[b].right) - Math.max(rects[a].left, rects[b].left);
          const y = Math.min(rects[a].bottom, rects[b].bottom) - Math.max(rects[a].top, rects[b].top);
          expect(x > 0 && y > 0, `${rects[a].id} and ${rects[b].id} overlap in step ${i + 1} (${x.toFixed(1)} x ${y.toFixed(1)}px)`).toBe(false);
        }
      }
    }
  });

  test("pins the six steps and moves through them as the page scrolls", async ({ page }) => {
    await page.goto("/");
    const story = page.locator("[data-scroll-story]");
    await expect(story).toBeAttached();
    const steps = page.getByRole("list", { name: "Steps" }).getByRole("button");
    await expect(steps).toHaveCount(6);
    // Every pose of all six steps fits inside the story's canvas (the scene checks this itself).
    await expect(page.locator("[data-scroll-story] [data-fit]")).toHaveAttribute("data-fit", "ok", { timeout: 30_000 });
    await expect(steps.nth(0)).toHaveAttribute("aria-current", "step");

    // The content stays on screen while the section scrolls past.
    await story.scrollIntoViewIfNeeded();
    const pinned = page.locator("[data-scroll-story] > .sticky");
    const topAt = async () => Math.round((await pinned.boundingBox()).y);
    await page.evaluate(() => {
      const el = document.querySelector("[data-scroll-story]");
      window.scrollTo(0, el.getBoundingClientRect().top + window.scrollY + 300);
    });
    const a = await topAt();
    await page.evaluate(() => window.scrollBy(0, 700));
    expect(await topAt()).toBe(a);

    for (const [index, title] of [
      [1, "Specialist agents score each section against your rubric."],
      [3, "Names never reach the model."],
      [5, "A person makes every decision."],
    ]) {
      await steps.nth(index).click();
      await expect(steps.nth(index)).toHaveAttribute("aria-current", "step", { timeout: 10_000 });
      await expect(page.getByRole("heading", { name: title })).toBeVisible();
    }
    // The fairness link lands on the Blind step.
    await expect(page.locator("#fairness")).toHaveCount(1);
  });
});

test.describe("fallbacks", () => {
  test("a phone gets the stacked cards and never downloads the 3D chunk", async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });
    const page = await ctx.newPage();
    const chunk = watchSceneChunk(page);
    await page.goto("/");
    await page.waitForTimeout(2500);
    await expect(page.locator("canvas")).toHaveCount(0);
    expect(chunk).toEqual([]);
    await expect(page.locator("#how-it-works ol > li")).toHaveCount(6);
    await expect(page.locator("[data-scroll-story]")).toHaveCount(0);
    await ctx.close();
  });

  test("a tablet gets the static hero and never downloads the 3D chunk", async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: 820, height: 1100 }, hasTouch: true, isMobile: true });
    const page = await ctx.newPage();
    const chunk = watchSceneChunk(page);
    await page.goto("/");
    await page.waitForTimeout(2500);
    await expect(page.locator("canvas")).toHaveCount(0);
    expect(chunk).toEqual([]);
    await ctx.close();
  });

  test("reduced motion gets static art, no pinning and no 3D download", async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, reducedMotion: "reduce" });
    const page = await ctx.newPage();
    const chunk = watchSceneChunk(page);
    await page.goto("/");
    await page.waitForTimeout(2500);
    await expect(page.locator("canvas")).toHaveCount(0);
    expect(chunk).toEqual([]);
    await expect(page.locator("[data-scroll-story]")).toHaveCount(0);
    await expect(page.getByRole("heading", { name: "Names never reach the model." })).toBeVisible();
    await ctx.close();
  });

  test("a device that asks to save data gets the static art", async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
    await ctx.addInitScript(() => {
      Object.defineProperty(navigator, "connection", { configurable: true, value: { saveData: true } });
    });
    const page = await ctx.newPage();
    const chunk = watchSceneChunk(page);
    await page.goto("/");
    await page.waitForTimeout(2500);
    await expect(page.locator("canvas")).toHaveCount(0);
    expect(chunk).toEqual([]);
    await ctx.close();
  });

  test("a low-end device gets the static art", async ({ browser }) => {
    const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
    await ctx.addInitScript(() => {
      Object.defineProperty(navigator, "hardwareConcurrency", { configurable: true, value: 2 });
    });
    const page = await ctx.newPage();
    const chunk = watchSceneChunk(page);
    await page.goto("/");
    await page.waitForTimeout(2500);
    await expect(page.locator("canvas")).toHaveCount(0);
    expect(chunk).toEqual([]);
    await ctx.close();
  });
});

test.describe("page transitions", () => {
  test.use({ viewport: { width: 1440, height: 900 } });

  test("the old page blurs out for about 240ms, then the new one is shown", async ({ page }) => {
    // Record every Web Animation the page starts: Motion runs the exit through element.animate and
    // the enter stagger uses it directly. Sampling frames is not enough, because on a runner without
    // a GPU the first blurred frame of a long page can take longer than the whole exit.
    await page.addInitScript(() => {
      window.__animations = [];
      const animate = Element.prototype.animate;
      Element.prototype.animate = function (keyframes, options) {
        const frames = Array.isArray(keyframes) ? keyframes : [keyframes];
        const values = {};
        for (const frame of frames)
          for (const [key, value] of Object.entries(frame)) {
            if (["offset", "easing", "composite"].includes(key)) continue;
            values[key] = [...(values[key] || []), ...[value].flat().map(String)];
          }
        const timing = typeof options === "number" ? { duration: options } : options || {};
        const record = {
          page: this.parentElement?.id === "main",
          values,
          duration: Number(timing.duration),
          delay: Number(timing.delay || 0),
          cancelled: false,
          finished: false,
        };
        window.__animations.push(record);
        const animation = animate.call(this, keyframes, options);
        // The development build mounts effects twice, so the first enter is cancelled before it ends
        // and run again. The page enter also cancels each animation once it has finished, to leave no
        // style behind; that cancel comes after it finished and does not count, or a runner slow
        // enough to finish the enter before the heading is checked would see no enter at all. This
        // handler is attached before the page's own, so it runs first.
        animation.finished.then(
          () => (record.finished = true),
          () => undefined
        );
        animation.addEventListener("cancel", () => (record.cancelled = !record.finished));
        return animation;
      };
    });
    await page.goto("/");
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await page.evaluate(() => (window.__animations.length = 0));
    await page.getByRole("link", { name: "Careers" }).first().click();
    await expect(page).toHaveURL(/\/careers$/);
    await expect(page.getByRole("heading", { name: /Open roles/i }).first()).toBeVisible();
    const started = await page.evaluate(() => window.__animations);
    // The exit: the old page fades from 1 to 0 and blurs from 0 to 12px, both over 240ms.
    const exit = started.filter((a) => a.page);
    expect(exit).toContainEqual(expect.objectContaining({ duration: 240, values: { opacity: [expect.stringMatching(/^1/), "0"] } }));
    expect(exit).toContainEqual(expect.objectContaining({ duration: 240, values: { filter: [expect.anything(), "blur(12px)"] } }));
    // Then the enter: the new page's blocks rise in from an 8px blur, 60ms apart.
    const enter = started.filter((a) => !a.page && !a.cancelled && a.values.filter?.[0] === "blur(8px)");
    expect(enter.length).toBeGreaterThan(1);
    expect(enter.map((a) => a.delay)).toEqual(enter.map((_, i) => i * 60));
    expect(enter.every((a) => a.duration === 420 && a.values.transform?.[0] === "translateY(16px)")).toBe(true);
    // Nothing is left behind: a stuck filter would break sticky and fixed elements.
    expect(await page.evaluate(() => getComputedStyle(document.querySelector("main > div")).filter)).toBe("none");
    expect(await page.evaluate(() => getComputedStyle(document.querySelector("main > div > div > *")).filter)).toBe("none");
  });

  test("a click that leaves the home page does not start the 3D scene", async ({ page }) => {
    const chunk = watchSceneChunk(page);
    await page.goto("/");
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    // The click is the visitor's first movement; it must not load the scene for a page that is going.
    const before = chunk.length;
    await page.getByRole("link", { name: "Careers" }).first().click();
    await expect(page.getByRole("heading", { name: /Open roles/i }).first()).toBeVisible();
    // The idle callback that would start the scene has a 2 second limit; wait past it.
    await page.waitForTimeout(2500);
    expect(chunk.slice(before)).toEqual([]);
  });

  test("an in-page link from another page still scrolls to its section", async ({ page }) => {
    await page.goto("/careers");
    await expect(page.getByRole("heading", { name: /Open roles/i }).first()).toBeVisible();
    await page.getByRole("link", { name: "How it works" }).first().click();
    await expect(page).toHaveURL(/#how-it-works$/);
    // The home page mounts only once the careers page has faded out, which on a runner without a
    // GPU can take seconds; wait for the section to exist, then for the scroll to reach it.
    const section = page.locator("#how-it-works");
    await expect(section).toBeAttached();
    await expect(section).toBeInViewport();
    // The page stays there: the scroll is not undone once the page has finished entering.
    await waitUntilSettled(page);
    await expect(section).toBeInViewport();
  });

  test("/login and /register keep their own blade animation and get no page transition", async ({ page }) => {
    await page.goto("/login");
    await expect(page.locator(".auth-card")).toBeVisible();
    const handle = await page.locator(".auth-card").elementHandle();
    await page.getByRole("link", { name: "Request access" }).click();
    await expect(page).toHaveURL(/\/register$/);
    // The same card element is still on the page: it was not removed and rebuilt for a transition,
    // and the screen was never blurred.
    expect(await handle.evaluate((el) => el.isConnected)).toBe(true);
    expect(await page.evaluate(() => getComputedStyle(document.querySelector("#root > div")).filter)).toBe("none");
    await page.getByRole("link", { name: "Sign in" }).click();
    await expect(page).toHaveURL(/\/login$/);
    expect(await handle.evaluate((el) => el.isConnected)).toBe(true);
  });

  test("leaving the sign-in page uses the exit", async ({ page }) => {
    await page.goto("/login");
    await expect(page.locator(".auth-card")).toBeVisible();
    const blurred = page.evaluate(
      () =>
        new Promise((resolve) => {
          const t0 = performance.now();
          const tick = () => {
            if (getComputedStyle(document.querySelector("#root > div")).filter.startsWith("blur")) return resolve(true);
            // The window starts before the click and must outlast a slow runner's click.
            if (performance.now() - t0 < 5000) requestAnimationFrame(tick);
            else resolve(false);
          };
          requestAnimationFrame(tick);
        })
    );
    await page.getByRole("link", { name: "CVere" }).first().click();
    expect(await blurred).toBe(true);
  });
});

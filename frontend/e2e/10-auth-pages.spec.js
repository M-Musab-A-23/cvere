// The sign-in and request access page: one card, one blade, /login and /register.
import { expect, test } from "@playwright/test";
import { checkA11y, USERS } from "./support/helpers.js";

const card = (page) => page.locator(".auth-card");
const blade = (page) => page.locator(".auth-blade");

// The blade's left edge, in card coordinates, once it has stopped.
async function bladeLeft(page) {
  return page.evaluate(() => {
    const c = document.querySelector(".auth-card").getBoundingClientRect();
    const b = document.querySelector(".auth-blade").getBoundingClientRect();
    return Math.round(b.left - c.left);
  });
}

test("the links switch the state both ways and the back button returns", async ({ page }) => {
  await page.goto("/login");
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  await expect(page.getByRole("textbox", { name: "Work email" })).toBeFocused();
  expect(await bladeLeft(page)).toBe(380);

  await page.getByRole("link", { name: "Request access" }).click();
  await expect(page).toHaveURL(/\/register$/);
  await expect(page.getByRole("heading", { name: "Request access" })).toBeVisible();
  // The blade slides 500px left; afterwards the first field of the new form has focus.
  await expect.poll(() => bladeLeft(page)).toBe(-120);
  await expect(page.getByRole("textbox", { name: "Full name" })).toBeFocused();
  await expect(page.getByRole("status").filter({ hasText: "Request access form" })).toHaveCount(1);

  await page.getByRole("link", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await expect.poll(() => bladeLeft(page)).toBe(380);
  await expect(page.getByRole("textbox", { name: "Work email" })).toBeFocused();

  await page.goBack();
  await expect(page).toHaveURL(/\/register$/);
  await expect(page.getByRole("heading", { name: "Request access" })).toBeVisible();
  await expect.poll(() => bladeLeft(page)).toBe(-120);
  await page.goBack();
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
});

test("a direct link to /register opens on request access", async ({ page }) => {
  await page.goto("/register");
  await expect(page.getByRole("heading", { name: "Request access" })).toBeVisible();
  expect(await bladeLeft(page)).toBe(-120);
  await expect(page.getByRole("textbox", { name: "Full name" })).toBeFocused();
});

test("only the transform is animated: 600ms, one easing, no fades", async ({ page }) => {
  await page.goto("/login");
  const style = await blade(page).evaluate((el) => {
    const s = getComputedStyle(el);
    return {
      property: s.transitionProperty,
      duration: s.transitionDuration,
      timing: s.transitionTimingFunction,
      clip: s.clipPath,
      willChange: s.willChange,
    };
  });
  expect(style.property).toBe("transform");
  expect(style.duration).toBe("0.6s");
  expect(style.timing).toBe("cubic-bezier(0.65, 0, 0.35, 1)");
  expect(style.willChange).toBe("transform");
  expect(style.clip).toContain("polygon");
  // No opacity transition on anything in the card.
  const fades = await card(page).evaluate((root) =>
    [root, ...root.querySelectorAll("*")].filter((el) => /opacity|all/.test(getComputedStyle(el).transitionProperty) && parseFloat(getComputedStyle(el).transitionDuration) > 0.2).length
  );
  expect(fades).toBe(0);
});

test("the form on the hidden side cannot be focused", async ({ page }) => {
  await page.goto("/login");
  const hidden = page.locator(".auth-form--request");
  await expect(hidden).toHaveAttribute("inert", "");
  await expect(hidden).toHaveAttribute("aria-hidden", "true");
  // Tab through the whole page: focus never lands in the hidden form.
  for (let i = 0; i < 14; i++) {
    await page.keyboard.press("Tab");
    expect(await page.evaluate(() => !!document.activeElement?.closest(".auth-form--request"))).toBe(false);
  }
  await hidden.locator("input").first().evaluate((el) => el.focus());
  expect(await page.evaluate(() => !!document.activeElement?.closest(".auth-form--request"))).toBe(false);

  await page.goto("/register");
  const signin = page.locator(".auth-form--signin");
  await expect(signin).toHaveAttribute("inert", "");
  await signin.locator("input").first().evaluate((el) => el.focus());
  expect(await page.evaluate(() => !!document.activeElement?.closest(".auth-form--signin"))).toBe(false);
});

test("both states pass axe", async ({ page }, testInfo) => {
  await page.goto("/login");
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  await checkA11y(page, testInfo, "auth-signin");
  await page.goto("/register");
  await expect(page.getByRole("heading", { name: "Request access" })).toBeVisible();
  await checkA11y(page, testInfo, "auth-request");
});

test.describe("reduced motion", () => {
  test.use({ reducedMotion: "reduce" });

  test("the switch is instant", async ({ page }) => {
    await page.goto("/login");
    await expect(blade(page)).toHaveCSS("transition-duration", "0s");
    await page.getByRole("link", { name: "Request access" }).click();
    // No waiting for a slide: the blade is already at its new place.
    await expect(page.getByRole("heading", { name: "Request access" })).toBeVisible();
    expect(await bladeLeft(page)).toBe(-120);
    await expect(page.getByRole("textbox", { name: "Full name" })).toBeFocused();
  });
});

test("a real sign-in reaches the staff area", async ({ page }) => {
  const user = USERS.recruiter;
  await page.goto("/login");
  await page.getByRole("textbox", { name: "Work email" }).fill(user.email);
  const password = page.locator('input[autocomplete="current-password"]');
  await password.fill(user.password);
  await page.getByRole("button", { name: "Show password" }).click();
  await expect(password).toHaveAttribute("type", "text");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/recruiter/);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
});

test("a visitor sent to /login lands back on the page they wanted", async ({ page }) => {
  const user = USERS.recruiter;
  await page.goto("/recruiter/jobs/new");
  await expect(page).toHaveURL(/\/login$/);
  // Going to request access and back keeps where the visitor was heading.
  await page.getByRole("link", { name: "Request access" }).click();
  await expect(page).toHaveURL(/\/register$/);
  await page.getByRole("link", { name: "Sign in" }).click();
  // Wait for the sign-in side to be the one showing, or the fill could land in the other form.
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  await page.getByRole("textbox", { name: "Work email" }).fill(user.email);
  await page.locator('input[autocomplete="current-password"]').fill(user.password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/recruiter\/jobs\/new$/);
});

test("the too-many-attempts message is shown clearly", async ({ page }) => {
  // Answered by the test, not the backend: real failures would count against this machine's
  // address and lock the sign-ins of the other scenarios.
  await page.route("**/api/auth/login", (route) =>
    route.fulfill({
      status: 429,
      contentType: "application/json",
      body: JSON.stringify({ detail: "Too many failed attempts. Try again in a few minutes." }),
    })
  );
  await page.goto("/login");
  await page.getByRole("textbox", { name: "Work email" }).fill("someone@e2e.test");
  await page.locator('input[autocomplete="current-password"]').fill("whatever-it-is");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "Too many failed attempts" })).toBeVisible();
  await expect(page).toHaveURL(/\/login$/);
});

test("a network failure is reported and the form stays", async ({ page }) => {
  await page.route("**/api/auth/login", (route) => route.abort());
  await page.goto("/login");
  await page.getByRole("textbox", { name: "Work email" }).fill("someone@e2e.test");
  await page.locator('input[autocomplete="current-password"]').fill("whatever-it-is");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "Could not reach the server" })).toBeVisible();
});

test("request access validates, then builds the mailto link and shows the address", async ({ page }) => {
  await page.goto("/register");
  await page.getByRole("button", { name: "Request access" }).click();
  await expect(page.getByText("Enter your full name.")).toBeVisible();
  await expect(page.getByText("Enter your work email.")).toBeVisible();

  // The request goes to a mail client, not the network. Keep the page from leaving.
  await page.route("mailto:*", (route) => route.abort());
  const requests = [];
  page.on("request", (r) => {
    if (r.url().includes("/api/")) requests.push(r.method());
  });
  await page.getByRole("textbox", { name: "Full name" }).fill("Sara Khan");
  await page.getByRole("textbox", { name: "Work email" }).fill("sara.khan@company.com");
  await page.getByRole("button", { name: "Request access" }).click();

  await expect(
    page.getByText("Your email app should open. An admin will create your account and send a one-time password.")
  ).toBeVisible();
  const link = page.getByRole("link", { name: "Open the email app again" });
  const href = await link.getAttribute("href");
  const address = (await page.getByTestId("access-address").textContent()).trim();
  const body = ["Please create a CVere account for me.", "", "Name: Sara Khan", "Email: sara.khan@company.com"].join("\r\n");
  expect(href).toBe(`mailto:${address}?subject=CVere%20access%20request&body=${encodeURIComponent(body)}`);
  expect(address).toMatch(/^[^@\s]+@[^@\s]+\.[^@\s]+$/);
  // Nothing about the request was sent to the backend.
  expect(requests.filter((m) => m !== "GET")).toEqual([]);
});

test.describe("mobile", () => {
  test.use({ viewport: { width: 390, height: 800 } });

  test("no blade, one column, a segmented control swaps the forms", async ({ page }) => {
    await page.goto("/login");
    await expect(blade(page)).toBeHidden();
    await expect(page.getByRole("link", { name: "Back to careers" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Request access" })).toHaveCount(0);

    await page.getByRole("radio", { name: "Request access" }).click();
    await expect(page).toHaveURL(/\/register$/);
    await expect(page.getByRole("heading", { name: "Request access" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Sign in" })).toHaveCount(0);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  });
});

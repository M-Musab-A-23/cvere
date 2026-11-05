// Candidate: browse the careers site, read the assessment criteria, apply with a PDF CV (the
// form's validation errors first), and get the status link.
import { expect, test } from "@playwright/test";
import { CANDIDATES, checkA11y, makePdf, needState, saveState } from "./support/helpers.js";

test.describe.configure({ mode: "serial" });

async function openJob(page, title) {
  await page.goto("/careers");
  await expect(page.getByRole("heading", { name: "Open positions" })).toBeVisible();
  await page.getByRole("link", { name: title }).click();
  await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();
}

async function apply(page, candidate) {
  await page.getByLabel("Full name").fill(candidate.name);
  await page.getByLabel("Email").fill(candidate.email);
  await page.getByLabel("CV").setInputFiles({
    name: `${candidate.name.replace(" ", "_")}_CV.pdf`,
    mimeType: "application/pdf",
    buffer: makePdf(candidate.cv),
  });
  await page.getByLabel(/I have read this and agree/).check();
  await page.getByRole("button", { name: "Submit application" }).click();
  await expect(page.getByRole("heading", { name: "Application received" })).toBeVisible();
  const link = await page.getByTestId("status-link").textContent();
  const token = link.split("/status/")[1];
  expect(token).toBeTruthy();
  return { link, token };
}

test("careers list and job page show the criteria", async ({ page }, testInfo) => {
  const { jobTitle, jobId } = needState("jobTitle", "jobId");
  await page.goto("/careers");
  await expect(page.getByRole("link", { name: jobTitle })).toBeVisible();
  await checkA11y(page, testInfo, "careers");

  await openJob(page, jobTitle);
  await expect(page).toHaveURL(new RegExp(`/careers/${jobId}$`));
  const criteria = page.getByRole("region", { name: "How you will be assessed" });
  const items = criteria.getByRole("listitem");
  await expect(items).toHaveCount(5);
  for (const name of ["Python", "API development", "PostgreSQL", "Docker", "Communication"]) {
    await expect(items.filter({ hasText: name })).toHaveCount(1);
  }
  await expect(items.filter({ hasText: "Python" })).toContainText("Required");
  await checkA11y(page, testInfo, "job");
});

test("the apply form explains what is missing, then accepts a PDF", async ({ page }, testInfo) => {
  const { jobTitle } = needState("jobTitle");
  await openJob(page, jobTitle);
  await page.getByRole("link", { name: "Apply for this role" }).click();
  await expect(page.getByRole("heading", { name: `Apply: ${jobTitle}` })).toBeVisible();
  await checkA11y(page, testInfo, "apply");

  await page.getByRole("button", { name: "Submit application" }).click();
  await expect(page.getByText("Enter your full name.")).toBeVisible();
  await expect(page.getByText("Enter your email address.")).toBeVisible();
  await expect(page.getByText("Attach your CV as a PDF.")).toBeVisible();
  await expect(page.getByText("You need to agree before you can apply.")).toBeVisible();
  await expect(page.getByLabel("Full name")).toBeFocused();
  await expect(page.getByLabel("Full name")).toHaveAttribute("aria-invalid", "true");

  // The consent text says how long the data is kept and which rights the candidate has.
  const consent = page.locator(".consent-text");
  await expect(consent).toContainText("180 days after this role closes");
  await expect(consent).toContainText("download a copy of your data");
  await expect(consent).toContainText("delete your application whenever you wish");

  await page.getByLabel("Email").fill("not-an-email");
  await page.getByLabel("GitHub").fill("not a link");
  await page.getByRole("button", { name: "Submit application" }).click();
  await expect(page.getByText("Enter a valid email address.")).toBeVisible();
  await expect(page.getByText("Enter a valid GitHub web address.")).toBeVisible();
  await page.getByLabel("GitHub").fill("");
  await checkA11y(page, testInfo, "apply-with-errors");

  const strong = await apply(page, CANDIDATES.strong);
  saveState({ strongToken: strong.token });

  await page.getByRole("link", { name: "Open your status page" }).click();
  await expect(page.getByRole("heading", { name: "Application status" })).toBeVisible();
  await expect(page.getByText(jobTitle)).toBeVisible();
  const yourData = page.getByRole("region", { name: "Your data" });
  await expect(yourData).toContainText("until 180 days after this job closes");
  await expect(yourData.getByRole("button", { name: "Download my data" })).toBeVisible();
  await expect(yourData.getByRole("button", { name: "Delete my application" })).toBeVisible();
  await checkA11y(page, testInfo, "status");
});

test("a second candidate applies", async ({ page }) => {
  const { jobTitle } = needState("jobTitle");
  await openJob(page, jobTitle);
  await page.getByRole("link", { name: "Apply for this role" }).click();
  const weak = await apply(page, CANDIDATES.weak);
  saveState({ weakToken: weak.token });
  await page.goto(`/status/${weak.token}`);
  await expect(page.getByText(/Current stage:/)).toBeVisible();
});

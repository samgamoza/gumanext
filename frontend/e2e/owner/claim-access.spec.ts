import type { Page } from "@playwright/test";
import { expect, test } from "../fixtures";

/** What the claim pages owe an owner on a small phone, with large text, or using a screen reader. */

const sideways = (page: Page) =>
  page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);

const openEverything = (page: Page) =>
  page.locator("details").evaluateAll((all) => all.forEach((d) => { (d as HTMLDetailsElement).open = true; }));

test.describe("the claim pages on a small screen", () => {
  test("nothing scrolls sideways at 320px, or with text at twice the size", async ({ page, reviewDraft, published }) => {
    for (const path of [`/start/${reviewDraft.token}`, `/claim/${published.subdomain}`, "/get-started"]) {
      await test.step(path.split("/")[1], async () => {
        await page.setViewportSize({ width: 320, height: 640 });
        await page.goto(path);
        await expect(page.locator("form").first()).toBeAttached();
        await openEverything(page);
        expect(await sideways(page), "at 320px").toBe(0);

        await page.setViewportSize({ width: 375, height: 740 });
        await page.addStyleTag({ content: "html { font-size: 200% }" });
        expect(await sideways(page), "with text at 200%").toBe(0);
      });
    }
  });

  test("the button at the bottom grows with its text", async ({ page, draftFor }, testInfo) => {
    test.skip(testInfo.project.name !== "phone", "the bar is for phones");
    await page.goto(`/start/${draftFor("signIn").token}`);
    const button = page.getByRole("link", { name: "Claim my website, free" });
    test.skip(!(await button.isVisible().catch(() => false)) && await page.getByText("It's online").isVisible(), "already claimed by another test");
    await page.addStyleTag({ content: "html { font-size: 200% }" });
    expect(await button.evaluate((el) => el.scrollHeight - el.clientHeight)).toBeLessThanOrEqual(0);
  });
});

test("each claim page names itself in the browser tab", async ({ page, reviewDraft, published }) => {
  const pages: [string, RegExp][] = [
    [`/start/${reviewDraft.token}`, /^(Your private website|Claim being checked) · /],
    ["/start/this-token-does-not-exist", /^We couldn't find this link · /],
    [`/claim/${published.subdomain}`, /^Claim your website · /],
    ["/claim/verify", /^This link is incomplete · /],
    ["/get-started", /^Get your free website · /],
  ];
  for (const [path, title] of pages) {
    await page.goto(path);
    await expect(page).toHaveTitle(title);
  }

  await page.goto("/start/this-token-does-not-exist");
  await expect(page).toHaveTitle(/^We couldn't find this link/);
  await page.getByRole("link", { name: "Or tell us about your business" }).click();   // and lets go on the way out
  await expect(page.getByRole("heading", { name: "Get your free website" })).toBeVisible();
  await expect(page).toHaveTitle(/^Get your free website · /);
});

test("opening a private link asks for the website once", async ({ page, reviewDraft }) => {
  // The page asks early, before its scripts arrive, and then reuses that answer. Asking twice would be slower.
  let asked = 0;
  page.on("request", (r) => { if (r.url().endsWith(`/public/start/${reviewDraft.token}`)) asked += 1; });
  await page.goto(`/start/${reviewDraft.token}`);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await page.waitForLoadState("networkidle");
  expect(asked).toBe(1);
});

test("a published website warns about a number that is not on record", async ({ page, published, stranger }) => {
  await page.goto(`/claim/${published.subdomain}`);
  await page.getByRole("radio", { name: /Text me a code/ }).check();
  await page.getByLabel("Your mobile number").fill(stranger.phone);
  await expect(page.getByText(/will check your claim before we hand the website over/)).toBeVisible();
});

test("asking to check a registration does not promise the website at once", async ({ page, published }) => {
  await page.goto(`/claim/${published.subdomain}`);
  await page.getByRole("radio", { name: /Check my business registration/ }).check();
  await expect(page.getByText("Our team then checks your registration.")).toBeVisible();
  await expect(page.getByText(/yours as soon as/)).toHaveCount(0);
});

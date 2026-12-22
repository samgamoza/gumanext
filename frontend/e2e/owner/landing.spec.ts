import { expect, test } from "../fixtures";
import { API_URL } from "../support/stack";

test.describe("landing page", () => {
  test("an owner finds their public website by its address", async ({ page, published }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { level: 1, name: /Your business website is already built/ })).toBeVisible();

    const find = page.locator("#find");
    await find.getByLabel("Your website address").fill(published.subdomain);
    await find.getByRole("button", { name: "Find my website" }).click();

    await expect(page).toHaveURL(new RegExp(`/claim/${published.subdomain}$`));
    await expect(page.getByRole("heading", { name: `Claim ${published.business_name}` })).toBeVisible();
  });

  test("a pasted full address still finds the website", async ({ page, published }) => {
    await page.goto("/");
    const find = page.locator("#find");
    await find.getByLabel("Your website address").fill(`https://${published.subdomain}.gumanext.dev/about`);
    await find.getByRole("button", { name: "Find my website" }).click();
    await expect(page).toHaveURL(new RegExp(`/claim/${published.subdomain}$`));
  });

  test("a website nobody has claimed yet is found, and its private link is texted to the number on record", async ({ page, reviewDraft, smsLink }) => {
    // This draft is never claimed during the run (one test leaves a claim on it waiting for review).
    await page.goto("/");
    const find = page.locator("#find");
    await find.getByLabel("Your website address").fill(reviewDraft.subdomain);
    await find.getByRole("button", { name: "Find my website" }).click();

    await test.step("the page finds it and shows nothing of the private site", async () => {
      await expect(page.getByRole("heading", { name: `Claim ${reviewDraft.business_name}` })).toBeVisible();
      await expect(page.getByRole("heading", { name: "Your website is ready, and still private" })).toBeVisible();
      await expect(page.getByText(`ending ${reviewDraft.phone.slice(-4)}`)).toBeVisible();
      await expect(page.getByRole("link", { name: "See the website" })).toHaveCount(0);
      await expect(page.locator("iframe")).toHaveCount(0);
    });

    await test.step("asking sends the link to the number on record", async () => {
      await page.getByRole("button", { name: "Text me my private link" }).click();
      await expect(page.getByRole("heading", { name: "Check your texts" })).toBeVisible();
    });

    await test.step("the link in the text opens the private preview", async () => {
      await page.goto(await smsLink(reviewDraft.phone, "/start/"));
      await expect(page.getByRole("heading", { level: 1 })).toContainText(reviewDraft.business_name);
    });
  });

  test("an address that does not exist says so and offers a way forward", async ({ page }) => {
    await page.goto("/claim/no-such-business-here");
    await expect(page.getByRole("heading", { name: "We couldn't find this website" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Ask us to make a website" })).toBeVisible();
  });

  test("the page still works when plan prices cannot be loaded", async ({ page }) => {
    await page.route(`${API_URL}/api/v1/billing/plans`, (route) => route.fulfill({ status: 500, body: "{}" }));
    await page.goto("/");
    await expect(page.getByRole("heading", { level: 1, name: /Your business website is already built/ })).toBeVisible();
    await expect(page.locator("#find").getByRole("button", { name: "Find my website" })).toBeEnabled();
  });

  test("the page does not scroll sideways", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    expect(overflow).toBeLessThanOrEqual(0);
  });
});

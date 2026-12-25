import { expect, test } from "../fixtures";
import { API_URL } from "../support/stack";

test.describe("landing page", () => {
  test("an owner finds their public website by its address", async ({ page, published }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { level: 1, name: /Your business website is already built/ })).toBeVisible();

    // Free sites come without the assistant by default, so nothing here may promise one.
    await expect(page.getByText(/^Get your business online for free\. When/)).toBeVisible();
    await expect(page.getByRole("heading", { name: "Free, once you turn it on" })).toHaveCount(1);
    await expect(page.getByText("up to a monthly allowance")).toHaveCount(0);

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

  test("the business name finds it as well as the address", async ({ page, published }) => {
    await page.goto("/");
    const find = page.locator("#find");
    await find.getByLabel("Your website address").fill(` ${published.business_name.toUpperCase()} `);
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

  test("the parts to play with answer the visitor", async ({ page }) => {
    // The promise of an assistant is made only while free sites come with one, which is off by default.
    await page.route(`${API_URL}/api/v1/public/features`, (route) => route.fulfill({ json: { free_ai_helper: true } }));
    await page.goto("/");

    await test.step("typing an address shows it in full, and in the closing question", async () => {
      await page.locator("#find").getByLabel("Your website address").fill("Aling Nena's Panaderia");
      await expect(page.getByText("aling-nena-s-panaderia.gumanext.dev", { exact: true })).toBeVisible();
      await expect(page.getByRole("heading", { name: "Is aling-nena-s-panaderia already on GumaNext?" })).toBeAttached();
    });

    await test.step("choosing a sample shows it instead of the one before", async () => {
      const kusina = page.getByRole("button", { name: "Kusina ni Aling Rosa" });
      const dental = page.getByRole("button", { name: "Sunrise Dental Care" });
      await expect(kusina).toHaveAttribute("aria-pressed", "true");
      await dental.click();
      await expect(dental).toHaveAttribute("aria-pressed", "true");
      await expect(kusina).toHaveAttribute("aria-pressed", "false");
    });

    await test.step("the assistant's answer follows the Sunday switch", async () => {
      const chat = page.getByRole("log", { name: "Sample chat" });
      await expect(chat.getByText("Sunday too")).toBeVisible();
      await page.getByText("Open on Sunday", { exact: false }).first().click();
      await expect(chat.getByText("We're closed on Sunday.")).toBeVisible();
      await page.getByRole("button", { name: /20 packed lunches/ }).click();
      await expect(chat.getByText("I'm not sure about that.")).toBeVisible();
    });

    await test.step("each problem says which plan covers it", async () => {
      const under = (plan: RegExp) => page.locator("#ai-for-business").getByRole("region", { name: plan });
      await expect(under(/^Free, up to a monthly allowance/)).toContainText("Open po ba kayo?");
      await expect(under(/Business plan/)).toContainText("book after you close");
      await expect(under(/^Free/)).not.toContainText("book after you close");
    });
  });

  test("the way around the page is always in reach", async ({ page }) => {
    await page.goto("/");
    const nav = page.getByRole("navigation", { name: "Main" });
    const menu = page.getByRole("button", { name: "Menu" });
    if (await menu.isVisible()) {
      await menu.click();
      await page.keyboard.press("Escape");
      await expect(menu).toHaveAttribute("aria-expanded", "false");
      await expect(menu).toBeFocused();
      await menu.click();
      await page.locator("#site-menu").getByRole("link", { name: "Plans" }).click();
      await expect(menu).toHaveAttribute("aria-expanded", "false");
    } else {
      await nav.getByRole("link", { name: "Plans" }).click();
      await expect(nav.getByRole("link", { name: "Find My Website" })).toBeVisible();
    }
    await expect(page.getByRole("heading", { name: "Free to start, and free to stay" })).toBeInViewport();
    await expect(page.getByRole("banner")).toBeInViewport();
  });

  test("the page does not scroll sideways", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    expect(overflow).toBeLessThanOrEqual(0);
  });
});

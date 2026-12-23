import { expect, test } from "../fixtures";
import { API_URL } from "../support/stack";

test.describe("landing page", () => {
  test("an owner finds their public website by its address", async ({ page, published }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { level: 1, name: /Your business website is already built/ })).toBeVisible();

    // Free sites come without the assistant by default, so nothing here may promise one.
    await expect(page.getByText("Get your business online for free.", { exact: true })).toBeVisible();
    await expect(page.getByText("Free, once you turn it on")).toHaveCount(2);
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
    // The chat is shown only while free sites come with the assistant, which is off by default.
    await page.route(`${API_URL}/api/v1/public/features`, (route) => route.fulfill({ json: { free_ai_helper: true } }));
    await page.goto("/");

    await test.step("a name and a trade build a sample site", async () => {
      await page.getByLabel("Type your business name").fill("Aling Nena's Panaderia");
      await page.getByRole("button", { name: "Bakeries" }).click();
      const site = page.getByTestId("built-site");
      await expect(site.getByText("Fresh bread every morning")).toBeVisible();
      await expect(site.getByText("aling-nenas-panaderia.gumanext.dev")).toBeVisible();
    });

    await test.step("the sample shop's hours follow the Sunday switch", async () => {
      await expect(page.getByText("Open every day, 6am to 8pm", { exact: true })).toBeVisible();
      await page.getByRole("switch", { name: "Open on Sunday" }).click();
      await expect(page.getByText("Open Monday to Saturday, 6am to 8pm", { exact: true })).toBeVisible();
      const chat = page.getByRole("log", { name: "Sample chat" });
      await chat.scrollIntoViewIfNeeded();
      await expect(chat.getByText("We're closed on Sunday.")).toBeVisible();
      await page.getByRole("button", { name: /20 packed lunches/ }).click();
      await expect(chat.getByText("I'm not sure about that.")).toBeVisible();
    });

    await test.step("the before and after moves with the arrow keys", async () => {
      const handle = page.getByLabel("Drag between the listing and the website");
      await handle.fill("50");
      await handle.press("ArrowRight");
      await expect(handle).toHaveValue("51");
    });

    await test.step("the menu leads to what we can take over, problem first", async () => {
      await expect(page.locator('header a[href="#ai-for-business"]')).toHaveText("AI for Business"); // hidden on phones
      const list = page.locator("#ai-for-business");
      await expect(list.getByRole("listitem").filter({ hasText: "Open po ba kayo?" })).toContainText("Free, up to a monthly allowance");
      await expect(list.getByRole("listitem").filter({ hasText: "book after you close" })).toContainText("Business");
    });

    await test.step("the cheapest plan that covers the need is pointed out", async () => {
      const match = page.locator("[data-match]");
      await expect(match).toContainText("Free");
      await page.getByRole("button", { name: "My own domain" }).click();
      await expect(match).toContainText("Professional");
      await page.getByRole("button", { name: "Bookings" }).click();
      await expect(match).toContainText("Business");
    });
  });

  test("the page does not scroll sideways", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    expect(overflow).toBeLessThanOrEqual(0);
  });
});

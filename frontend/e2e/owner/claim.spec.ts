import { expect, test } from "../fixtures";
import { ClaimFlow } from "../pages/claim-flow";
import { Portal } from "../pages/portal";
import { SignIn } from "../pages/sign-in";

test.describe("claiming a website from a private link", () => {
  test("by text code, with the number on record: the site publishes and the portal opens", async ({ page, draftFor, ownerOf, stranger, smsCode }) => {
    const draft = draftFor("smsClaim");
    const owner = ownerOf(draft);
    const claim = new ClaimFlow(page);

    await test.step("a number that is not on record is flagged before continuing", async () => {
      await claim.openPrivateLink(draft);
      const warning = page.getByText(/That isn't the number we have for this business/);
      await claim.form.getByLabel("Your mobile number").fill(stranger.phone);
      await expect(warning).toBeVisible();
      await claim.form.getByLabel("Your mobile number").fill(owner.phone);
      await expect(warning).toBeHidden();
    });

    await test.step("ask for a code: the new step takes the focus and names the tab", async () => {
      await claim.askForTextCode(owner);
      await expect(page.getByRole("heading", { name: "Enter your code" })).toBeFocused();
      await expect(page).toHaveTitle(/^Enter your code · /);
    });

    await test.step("the code step survives a reload", async () => {
      await page.reload();
      await expect(page.getByRole("heading", { name: "Enter your code" })).toBeVisible();
    });

    await test.step("a wrong code is refused and says how many tries are left", async () => {
      await claim.submitCode("000000", owner.password);
      await expect(page.getByText(/tr(y|ies) left/)).toBeVisible();
      await expect(claim.codeInput).toBeFocused();   // ready for another try
    });

    await test.step("the right code publishes the site and opens the portal", async () => {
      await claim.submitCode(await smsCode(owner.phone), owner.password);
      await new Portal(page).expectHome(draft.business_name);
    });

    await test.step("the private link now says the site is claimed", async () => {
      await page.goto(`/start/${draft.token}`);
      await expect(page.getByRole("heading", { name: `${draft.business_name} is claimed` })).toBeVisible();
    });
  });

  test("by email link, with the email on record: the owner sets a password and the portal opens", async ({ page, draftFor, ownerOf, emailLink }) => {
    const draft = draftFor("emailClaim");
    const owner = ownerOf(draft);
    const claim = new ClaimFlow(page);
    await claim.openPrivateLink(draft);
    await claim.askForEmailLink(owner);

    await page.goto(await emailLink(owner.email, "/claim/verify"));
    await expect(page.getByRole("heading", { name: `Ready to put ${draft.business_name} online?` })).toBeVisible();
    await page.getByLabel("Choose a password").fill(owner.password);
    await page.getByRole("button", { name: "Publish my website" }).click();

    await new Portal(page).expectHome(draft.business_name);
  });

  test("a link that was never issued is explained and offers a way back to the website", async ({ page }) => {
    await page.goto("/start/this-token-does-not-exist");
    await expect(page.getByRole("heading", { name: "We couldn't find this link" })).toBeVisible();
    await page.getByRole("link", { name: "Find my website" }).click();
    await expect(page).toHaveURL(/#find$/);
  });

  test("an expired link sends a new one to the contact on record in one tap", async ({ page }) => {
    // Links last weeks, so the API's two answers are stood in for here; its own tests cover the real ones.
    await page.route("**/api/v1/public/start/an-old-link", (route) =>
      route.fulfill({ status: 410, json: { error: "link_expired", message: "This link has expired." } }));
    await page.route("**/api/v1/public/start/an-old-link/new-link", (route) =>
      route.fulfill({ json: { channel: "sms", sent_to: "********0199" } }));
    await page.goto("/start/an-old-link");
    await expect(page.getByRole("heading", { name: "This link has expired" })).toBeVisible();
    await page.getByRole("button", { name: "Send me a new link" }).click();
    await expect(page.getByRole("heading", { name: "Check your texts" })).toBeVisible();
    await expect(page.getByText("the number ending 0199")).toBeVisible();
  });
});

test.describe("claims that are not handed over automatically", () => {
  test("a number that is not on record goes to staff for review, and nothing is published", async ({ page, browser, reviewDraft, stranger, smsCode, stack }, testInfo) => {
    test.skip(testInfo.project.name !== "desktop", "one draft is reserved for this; it runs once");
    const claim = new ClaimFlow(page);

    await test.step("a stranger verifies their own number", async () => {
      await claim.openPrivateLink(reviewDraft);
      await claim.askForTextCode(stranger);
      await expect(page.getByRole("button", { name: "Publish my website" })).toHaveCount(0);   // it won't, so don't say it
      await claim.submitCode(await smsCode(stranger.phone), stranger.password);
    });

    await test.step("they are told the claim is being checked, and are not let into the portal", async () => {
      await expect(page.getByRole("heading", { name: "Thank you. We're checking your claim." })).toBeFocused();
      await expect(page).not.toHaveURL(/\/portal/);
      await expect(page.getByText(`text the number ending ${stranger.phone.slice(-4)}`)).toBeVisible();
    });

    await test.step("someone else opening the link sees the claim is being checked, and can still claim", async () => {
      const context = await browser.newContext();
      const other = await context.newPage();
      await other.goto(page.url());
      await expect(other.getByRole("heading", { name: "This website's claim is being checked" })).toBeVisible();
      await other.getByRole("button", { name: /It wasn't me/ }).click();
      await expect(other.getByRole("heading", { name: "Claim your website" })).toBeVisible();
      await context.close();
    });

    await test.step("staff see the claim waiting", async () => {
      const context = await browser.newContext();
      const staff = await context.newPage();
      await staff.goto(`${new URL(page.url()).origin}/login`);
      await new SignIn(staff).signIn(stack.staff.email, stack.staff.password);
      await staff.getByRole("link", { name: "Claims", exact: true }).click();
      const row = staff.getByRole("row").filter({ hasText: stranger.name });
      await expect(row).toContainText("manual review");
      await expect(row).toContainText(reviewDraft.business_name);   // which business the claim is for
      await staff.setViewportSize({ width: 320, height: 700 });   // and can decide it from a phone
      const approve = await row.getByRole("button", { name: "Approve" }).boundingBox();
      expect(approve!.x + approve!.width).toBeLessThanOrEqual(300);
      await context.close();
    });
  });

  test("an email address we cannot use is refused in plain words", async ({ page, published, stranger }) => {
    const claim = new ClaimFlow(page);
    await claim.openByAddress(published);
    await claim.form.getByLabel("Your name").fill(stranger.name);
    await claim.form.getByRole("radio", { name: /Email me a link/ }).check();
    await claim.form.getByLabel("Your email").fill("owner@shop.test");   // a reserved domain: no mail can reach it
    await claim.continueButton.click();
    await expect(page.getByText("That email address doesn't look right. Check it and try again.")).toBeVisible();
    await expect(page.getByText(/claimant_email|special-use/)).toHaveCount(0);
  });

  test("a number that is not a mobile number is refused before any code is sent", async ({ page, published, stranger }) => {
    const claim = new ClaimFlow(page);
    await claim.openByAddress(published);
    await claim.form.getByLabel("Your name").fill(stranger.name);
    await claim.form.getByRole("radio", { name: /Text me a code/ }).check();
    await claim.form.getByLabel("Your mobile number").fill("12345");
    await claim.continueButton.click();
    await expect(page.getByText(/mobile number that can receive texts/)).toBeVisible();
    await expect(page.getByRole("heading", { name: "Enter your code" })).toBeHidden();
  });
});

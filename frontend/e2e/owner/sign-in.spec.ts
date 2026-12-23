import { expect, test } from "../fixtures";
import { ClaimFlow } from "../pages/claim-flow";
import { Portal } from "../pages/portal";
import { SignIn } from "../pages/sign-in";

test.describe("signing in", () => {
  test("an owner who claimed by text signs in with their mobile number, and can replace a forgotten password", async ({ page, draftFor, ownerOf, smsCode, smsLink }) => {
    const draft = draftFor("signIn");
    const owner = ownerOf(draft);
    const claim = new ClaimFlow(page);
    const portal = new Portal(page);
    const signIn = new SignIn(page);

    await test.step("claim a website, then sign out", async () => {
      await claim.openPrivateLink(draft);
      await claim.askForTextCode(owner);
      await claim.submitCode(await smsCode(owner.phone), owner.password);
      await portal.expectHome(draft.business_name);
      await portal.signOut();
    });

    await test.step("the wrong password is refused", async () => {
      await signIn.signIn(owner.phone, "not-the-password");
      await expect(page.getByRole("status")).toBeVisible();
      await expect(page).toHaveURL(/\/login$/);
    });

    await test.step("the right one opens the portal", async () => {
      await signIn.signIn(owner.phone, owner.password);
      await portal.expectHome(draft.business_name);
    });

    const chosen = `New-${owner.password}`;
    await test.step("having forgotten it, they ask for a link", async () => {
      await portal.signOut();
      await page.getByRole("link", { name: "Forgot your password?" }).click();
      await expect(page.getByRole("heading", { name: "Forgot your password?" })).toBeVisible();   // both pages have this field
      await page.getByLabel("Email or mobile number").fill(owner.phone);
      await page.getByRole("button", { name: "Send me a link" }).click();
      await expect(page.getByRole("heading", { name: "Check your texts" })).toBeFocused();
    });

    const link = await smsLink(owner.phone, "/reset-password");
    await test.step("choosing a new password opens the portal", async () => {
      await page.goto(link);
      await page.getByLabel("New password").fill(chosen);
      await page.getByRole("button", { name: "Save and sign in" }).click();
      await portal.expectHome(draft.business_name);
    });

    await test.step("the link does not work twice, and says how to get another", async () => {
      await page.goto(link);
      await page.getByLabel("New password").fill(`${chosen}-again`);
      await page.getByRole("button", { name: "Save and sign in" }).click();
      await expect(page.getByRole("heading", { name: "This link doesn't work any more" })).toBeFocused();
      await expect(page.getByRole("link", { name: "Send me a new link" })).toBeVisible();
    });

    await test.step("only the new password signs in", async () => {
      await signIn.goto();
      await signIn.signIn(owner.phone, owner.password);
      await expect(page.getByRole("status")).toBeVisible();
      await signIn.signIn(owner.phone, chosen);
      await portal.expectHome(draft.business_name);
    });
  });

  test("the portal sends a visitor who is not signed in to the sign-in page", async ({ page }) => {
    await page.goto("/portal");
    await expect(page).toHaveURL(/\/login$/);
    await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  });

  test("the staff console sends a visitor who is not signed in to the staff sign-in", async ({ page }) => {
    await page.goto("/admin");
    await expect(page).toHaveURL(/\/admin\/login\?next=%2Fadmin$/);
    await expect(page.getByRole("heading", { name: "Staff sign-in" })).toBeVisible();
  });
});

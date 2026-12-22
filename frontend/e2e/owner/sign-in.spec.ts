import { expect, test } from "../fixtures";
import { ClaimFlow } from "../pages/claim-flow";
import { Portal } from "../pages/portal";
import { SignIn } from "../pages/sign-in";

test.describe("signing in", () => {
  test("an owner who claimed by text signs in with their mobile number", async ({ page, draftFor, ownerOf, smsCode }) => {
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

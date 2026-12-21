import crypto from "node:crypto";
import type { Page } from "@playwright/test";
import { expect, test } from "../fixtures";
import { API_URL } from "../support/stack";

async function signIn(page: Page, email: string, password: string) {
  await page.getByLabel("Work email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in to the console" }).click();
}

test.describe("staff sign-in", () => {
  test("a console page opened while signed out asks staff to sign in, then opens", async ({ page, stack }) => {
    await page.goto("/admin/claims");
    await expect(page).toHaveURL(/\/admin\/login\?next=%2Fadmin%2Fclaims$/);
    await expect(page.getByRole("heading", { name: "Staff sign-in" })).toBeVisible();

    await signIn(page, stack.staff.email, stack.staff.password);
    await expect(page).toHaveURL(/\/admin\/claims$/);
    await expect(page.getByRole("heading", { name: "Claims", exact: true })).toBeVisible();
  });

  test("signing out of the console returns to the staff sign-in", async ({ staffPage: page }) => {
    await page.getByRole("button", { name: "Sign out" }).last().click();
    await expect(page).toHaveURL(/\/admin\/login$/);
    await page.goto("/admin");
    await expect(page).toHaveURL(/\/admin\/login\?next=%2Fadmin$/);   // the session really ended
  });

  test("a return address outside the console is ignored", async ({ page, stack }) => {
    await page.goto(`/admin/login?next=${encodeURIComponent("https://example.com/")}`);
    await signIn(page, stack.staff.email, stack.staff.password);
    await expect(page).toHaveURL(/\/admin$/);
  });

  test("a business owner's account is turned away and pointed to its own sign-in", async ({ staffPage, browser }) => {
    // An owner account, made through the admin API so no seeded draft is used up.
    const token = await staffPage.evaluate(() => localStorage.getItem("gn_access"));
    const owner = { email: `owner-${crypto.randomBytes(4).toString("hex")}@e2e.gumanext.dev`,
      password: `Pw-${crypto.randomBytes(8).toString("hex")}!` };
    const made = await staffPage.request.post(`${API_URL}/api/v1/admin/users`, {
      headers: { Authorization: `Bearer ${token}` }, data: { ...owner, role: "customer" },
    });
    expect(made.status(), await made.text()).toBe(201);

    const context = await browser.newContext();   // the owner, in a session of their own
    const fresh = await context.newPage();
    await fresh.goto(`${new URL(staffPage.url()).origin}/admin/login`);
    await signIn(fresh, owner.email, owner.password);
    await expect(fresh.getByRole("alert").filter({ hasText: "business owner" })).toBeVisible();
    expect(await fresh.evaluate(() => localStorage.getItem("gn_access")), "not left signed in").toBeNull();
    await fresh.getByRole("link", { name: "Sign in to manage your website" }).click();
    await expect(fresh).toHaveURL(/\/login$/);
    await context.close();
  });

  test("the staff sign-in is kept out of search engines", async ({ page }) => {
    await page.goto("/admin/login");
    await expect(page.locator('meta[name="robots"]')).toHaveAttribute("content", /noindex/);
  });
});

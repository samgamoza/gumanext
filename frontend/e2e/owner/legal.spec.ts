import { expect, test } from "../fixtures";

test("privacy and terms are one tap from the forms, and say they are drafts until approved", async ({ page }) => {
  await page.goto("/get-started");
  const form = page.locator("form");
  await expect(form.getByRole("link", { name: "privacy notice" })).toHaveAttribute("href", "/privacy");
  await expect(form.getByText("By continuing you agree")).toHaveCount(0);   // nobody is asked to agree to a draft
  for (const [path, title] of [["/privacy", "Privacy"], ["/terms", "Terms"]]) {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();
    await expect(page.getByText("This is a draft.")).toBeVisible();
    await expect(page.locator('meta[name="robots"]')).toHaveAttribute("content", /noindex/);
  }
});

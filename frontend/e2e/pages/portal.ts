import { expect, type Page } from "@playwright/test";

/** The owner portal: what an owner sees after claiming, and from then on when they sign in. */
export class Portal {
  constructor(readonly page: Page) {}

  async expectHome(businessName: string) {
    await expect(this.page).toHaveURL(/\/portal$/);
    await expect(this.page.getByRole("heading", { level: 1, name: businessName })).toBeVisible();
  }

  async open(section: string) {
    await this.page.getByRole("link", { name: section, exact: true }).click();
  }

  async signOut() {
    await this.page.getByRole("button", { name: "Sign out" }).click();
    await expect(this.page).toHaveURL(/\/login$/);
  }
}

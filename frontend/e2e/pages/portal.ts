import { expect, type Page } from "@playwright/test";

/** The owner portal: what an owner sees after claiming, and from then on when they sign in. */
export class Portal {
  constructor(readonly page: Page) {}

  async expectHome(businessName: string) {
    await expect(this.page).toHaveURL(/\/portal$/);
    await expect(this.page.getByRole("heading", { level: 1, name: businessName })).toBeVisible();
  }

  /** Phones have a bar at the bottom: four sections under short names, and the rest behind "More". */
  private readonly tabs: Record<string, string> = {
    "Overview": "Overview", "Customer Inquiries": "Inquiries", "Customer Assistant": "Assistant", "Bookings": "Bookings",
  };

  /** Opens the "More" sheet on phones. False on a wide screen, where there is none. */
  private async showMore(): Promise<boolean> {
    const more = this.page.getByRole("button", { name: "More", exact: true });
    if (!(await more.isVisible())) return false;
    if (await more.getAttribute("aria-expanded") === "false") await more.click();
    return true;
  }

  async open(section: string) {
    const go = (nav: string, link: string) =>
      this.page.getByRole("navigation", { name: nav }).getByRole("link", { name: link, exact: true }).click();
    await expect(this.page.getByRole("link", { name: "Overview", exact: true })).toBeVisible();   // the menu is there
    const bar = this.page.getByRole("navigation", { name: "Main sections" });
    if (this.tabs[section] && await bar.isVisible()) await go("Main sections", this.tabs[section]);
    else if (await this.showMore()) await go("More sections", section);
    else await go("Portal", section);
  }

  async signOut() {
    await this.showMore();
    await this.page.getByRole("button", { name: "Sign out" }).click();
    await expect(this.page).toHaveURL(/\/login$/);
  }
}

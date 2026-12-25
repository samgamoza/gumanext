import type { Page } from "@playwright/test";
import { expect, test } from "../fixtures";

// The narrowest phone we support. Staff approve claims and publish sites from here too.
test.use({ viewport: { width: 320, height: 700 }, hasTouch: true });

const menu = (page: Page) => page.getByRole("button", { name: /^Menu/ });

/** Buttons and links a person would have to swipe sideways to find. */
const outOfReach = (page: Page) => page.evaluate(() => [...document.querySelectorAll("main :is(button, a, select, input)")].filter((el) => {
  const box = el.getBoundingClientRect();
  if (!box.width || el.closest('[role="tablist"]')) return false;
  let right = innerWidth;
  for (let p = el.parentElement; p; p = p.parentElement) if (getComputedStyle(p).overflowX !== "visible") right = Math.min(right, p.getBoundingClientRect().right);
  return box.right > right + 1;
}).map((el) => el.getAttribute("aria-label") || el.textContent?.trim() || el.tagName));

test.describe("the staff console on a phone", () => {
  test("the menu names the section you are in, and opens every other one", async ({ staffPage: page }) => {
    await expect(menu(page)).toHaveAccessibleName(/Overview$/);
    await expect(page.getByRole("link", { name: "Claims", exact: true })).toBeHidden();

    await menu(page).click();
    await expect(page.getByRole("navigation", { name: "Staff" }).getByRole("link")).toHaveCount(17);
    await page.getByRole("link", { name: "Settings", exact: true }).click();   // the last one is in reach
    await expect(page.getByRole("heading", { level: 1, name: "Settings" })).toBeVisible();
    await expect(menu(page)).toHaveAccessibleName(/Settings$/);
    await expect(page.getByRole("link", { name: "Claims", exact: true })).toBeHidden();   // it closed behind them

    await menu(page).click();
    await page.keyboard.press("Escape");
    await expect(menu(page)).toHaveAttribute("aria-expanded", "false");
    await expect(menu(page)).toBeFocused();
  });

  test("signing out is in the menu", async ({ staffPage: page }) => {
    await menu(page).click();
    await page.getByRole("button", { name: "Sign out" }).click();
    await expect(page).toHaveURL(/\/admin\/login$/);
  });

  test("a row is a card with its headings and its buttons in view", async ({ staffPage: page, published }) => {
    await page.goto("/admin/websites");
    const card = page.getByRole("row").filter({ hasText: published.business_name });
    await expect(card.getByRole("button", { name: "Unpublish" })).toBeVisible();
    expect(await card.locator("td").nth(1).evaluate((td) => {
      const label = getComputedStyle(td, "::before").content;
      return label.startsWith("var(") ? getComputedStyle(td).getPropertyValue("--h2") : label;
    })).toBe('"Template"');
    expect(await outOfReach(page)).toEqual([]);

    await page.goto("/admin/pipeline");
    await page.getByRole("button", { name: "Timeline" }).first().click();
    await expect(page.getByRole("button", { name: "Hide timeline" })).toBeVisible();
    expect(await outOfReach(page)).toEqual([]);
  });

  test("no page hides a control off to the side", async ({ staffPage: page }) => {
    test.slow();
    for (const path of ["", "/metrics", "/discovery", "/businesses", "/jobs", "/claims", "/outreach", "/suppressions", "/contact-rules", "/templates", "/photos", "/taxonomy", "/activity", "/users", "/settings"]) {
      await test.step(`/admin${path}`, async () => {
        await page.goto(`/admin${path}`);
        await page.waitForLoadState("networkidle");
        // Section tabs may slide sideways; they show a cut-off word at the edge.
        expect((await outOfReach(page)).filter((name) => !/^(Approved|Rejected|Awaiting verification|Succeeded|Failed|All)$/i.test(name))).toEqual([]);
        expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), "the page fits the screen").toBeLessThanOrEqual(0);
      });
    }
  });
});

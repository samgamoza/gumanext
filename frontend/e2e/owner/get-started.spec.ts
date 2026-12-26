import { expect, test } from "../fixtures";
import { API_URL } from "../support/stack";

test("a business with no website asks for one, describing it in its own words", async ({ page, stranger: owner }) => {
  await page.goto("/get-started");
  await page.getByLabel("Business name").fill(`Test Bakery ${owner.name.slice(-8)}`);
  await page.getByLabel("What does your business do?").fill("We bake pandesal and cakes, and take custom orders.");
  await page.getByRole("button", { name: "Find my type of business" }).click();

  await expect(page.getByText("We think it's this. Is that right?")).toBeVisible();
  await expect(page.getByRole("radio", { name: /Bakery or cake shop/ })).toBeChecked();
  await expect(page.getByText("Your website will have")).toBeVisible();
  await expect(page.getByRole("button", { name: "Remove Cakes" })).toBeVisible(); // what they sell, in their words

  await page.getByLabel("Country").selectOption("United States");
  await page.getByLabel("Town or city").fill("San Fernando");
  await page.getByLabel("Your name").fill(owner.name);
  await page.getByLabel("Your email").fill(owner.email);
  await page.getByRole("button", { name: "Build my website" }).click();

  const confirmation = page.getByRole("status").filter({ hasText: "building your website" });
  await expect(confirmation).toBeVisible();
  await expect(confirmation).toContainText(owner.email);
});

test("an unclear description gets one question, and the answer decides", async ({ page }) => {
  await page.goto("/get-started");
  await page.getByLabel("What does your business do?").fill("I sell rice, vegetables, eggs and grocery products.");
  await page.getByRole("button", { name: "Find my type of business" }).click();

  await expect(page.getByText("Who are your main customers?")).toBeVisible();
  await page.getByRole("button", { name: "Restaurants, stores and other businesses" }).click();
  await expect(page.getByRole("radio", { name: /Food wholesaler or distributor/ })).toBeChecked();
});

test("an owner can search the list instead, in Filipino too", async ({ page }) => {
  await page.goto("/get-started");
  await page.getByRole("button", { name: "Or choose from a list" }).click();
  await page.getByLabel("Find your type of business").fill("talyer");
  // The search result, not the "Car or motorcycle services" group whose examples also mention it.
  await page.getByRole("button", { name: "Auto repair shop Car or motorcycle services", exact: true }).click();
  await expect(page.getByText("Your type of business:")).toContainText("Auto repair shop");
});

test("the form says so when no type of business was chosen", async ({ page }) => {
  await page.goto("/get-started");
  await page.getByLabel("Business name").fill("Nameless Shop");
  await page.getByLabel("Country").selectOption("United States");
  await page.getByLabel("Town or city").fill("Daly City");
  await page.getByLabel("Your name").fill("Ana Lim");
  await page.getByLabel("Your email").fill("ana.lim@e2e.gumanext.dev");
  await page.getByRole("button", { name: "Build my website" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "Tell us what your business does" })).toBeVisible();
});

test("the country must be chosen, and its list can be loaded again", async ({ page }) => {
  await page.route(`${API_URL}/api/v1/public/countries`, (route) => route.fulfill({ status: 500, body: "{}" }));
  await page.goto("/get-started");
  await expect(page.getByText("We couldn't load the list of countries.")).toBeVisible();
  await page.unrouteAll({ behavior: "wait" });
  await page.getByRole("button", { name: "Try again" }).click();

  const country = page.getByLabel("Country");
  await expect(country).toHaveValue(""); // never guessed
  await country.selectOption("United Kingdom");
  await expect(country).toHaveValue("GB");
  await expect(country.getByRole("option", { name: "Philippines" })).toHaveCount(0); // not launched there
});

import crypto from "node:crypto";
import { expect, test } from "../fixtures";
import { API_URL } from "../support/stack";

const PAGES: [link: string, heading: string][] = [
  ["Company metrics", "Company metrics"],
  ["Discovery", "Discovery"],
  ["Businesses", "Businesses"],
  ["Websites", "Websites"],
  ["Factory jobs", "Factory jobs"],
  ["Claims", "Claims"],
  ["Pipeline", "Pipeline"],
  ["Email campaigns", "Outreach"],
  ["Do-not-contact", "Do-not-contact"],
  ["Contact rules", "Contact rules"],
  ["Business types", "Business taxonomy"],
  ["Templates", "Templates"],
  ["Photo library", "Photo library"],
  ["Activity log", "Activity log"],
  ["Users", "Users"],
  ["Settings", "Settings"],
];

test.describe("staff console", () => {
  test("every page opens without an error", async ({ staffPage: page }) => {
    const errors: string[] = [];
    page.on("pageerror", (error) => errors.push(error.message));
    for (const [link, heading] of PAGES) {
      await test.step(link, async () => {
        await page.getByRole("link", { name: link, exact: true }).click();
        await expect(page.getByRole("heading", { level: 1, name: heading })).toBeVisible();
      });
    }
    expect(errors, "no page threw an error").toEqual([]);
  });

  test("the pipeline tabs switch", async ({ staffPage: page }) => {
    await page.getByRole("link", { name: "Pipeline", exact: true }).click();
    for (const tab of ["Playbook", "Tasks", "Status", "Prospects"]) {
      await page.getByRole("tab", { name: tab }).click();
      await expect(page.getByRole("tab", { name: tab })).toHaveAttribute("aria-selected", "true");
    }
  });

  test("editing a live site says whether visitors see it", async ({ staffPage: page, published }) => {
    // The save and the publishing history are stood in for, so nothing changes.
    let result = "failed";
    await page.route("**/websites/*/content", async (route) => {
      if (route.request().method() === "PUT") await route.fulfill({ json: await (await route.fetch({ method: "GET" })).json() });
      else await route.continue();
    });
    await page.route("**/websites/*/deployments", async (route) => {
      const history = await (await route.fetch()).json();
      await route.fulfill({ json: [{ ...history[0], id: "last-try", status: result }, ...history] });
    });
    await page.getByRole("link", { name: "Websites", exact: true }).click();
    await page.getByRole("link", { name: published.business_name, exact: true }).click();
    const edit = async (text: string) => {
      await page.getByLabel("Headline", { exact: true }).fill(text);
      await page.getByRole("button", { name: "Save and update the live site" }).and(page.locator(":enabled")).click();
    };
    await edit("Seen later");
    await expect(page.getByText(/^Hero saved, but the live site couldn't be updated/)).toBeVisible();
    await expect(page.getByText("Hero saved and the live site updated.")).toHaveCount(0);
    result = "succeeded";
    await edit("Seen now");
    await expect(page.getByText("Hero saved and the live site updated.")).toBeVisible();
    await page.unrouteAll({ behavior: "wait" });
  });

  test("a campaign's country picks its sources and shows its contact rules", async ({ staffPage: page }) => {
    await page.getByRole("link", { name: "Discovery", exact: true }).click();
    await page.getByRole("button", { name: "New campaign" }).click();
    const register = page.getByRole("checkbox", { name: /Norway business register/ });
    await expect(register).toHaveCount(0);                       // the Philippines: not a source here
    await page.getByRole("combobox", { name: /^Country/ }).selectOption("NO");
    await expect(register).toBeVisible();
    await expect(page.getByText("Contact rules for Norway: 0 of 8 reviewed")).toBeVisible();
    await page.getByRole("link", { name: "Review Norway's contact rules" }).click();
    await expect(page.getByRole("heading", { name: "Contact rules" })).toBeVisible();
    await expect(page.getByText("fixed by law").first()).toBeVisible();   // AI calls in Europe need consent
  });

  test("an admin changes the dollar price, then switches to pesos and back", async ({ staffPage: page }) => {
    const publicPrices = async () => {
      const plans: { code: string; currency: string; price_monthly_cents: number }[] = await (await page.request.get(`${API_URL}/api/v1/billing/plans`)).json();
      expect(plans.map((p) => p.code)).toEqual(["free", "professional", "business"]);
      const plan = plans.find((p) => p.code === "professional")!;
      return `${plan.currency} ${plan.price_monthly_cents}`;
    };
    expect(await publicPrices()).toBe("USD 1000");
    await page.getByRole("link", { name: "Settings", exact: true }).click();
    const currency = page.getByRole("combobox", { name: /^Default currency/ });
    const save = page.getByRole("button", { name: "Save", exact: true });
    await expect(save).toBeDisabled();                           // nothing has changed yet
    await expect(currency).toHaveValue("USD");
    await page.getByRole("spinbutton", { name: "Professional price in US dollar" }).fill("7.50");
    await save.click();
    await expect(page.getByText("New visitors now see prices in US dollar")).toBeVisible();
    expect(await publicPrices()).toBe("USD 750");

    // Turning dollars off moves the default back to pesos.
    await page.getByRole("checkbox", { name: /US dollar/ }).uncheck();
    await expect(currency).toHaveValue("PHP");
    await expect(page.getByRole("checkbox", { name: /Philippine peso/ })).toBeDisabled();
    await save.click();
    await expect(page.getByText("New visitors now see prices in Philippine peso")).toBeVisible();
    expect(await publicPrices()).toBe("PHP 64900");
    await page.getByRole("checkbox", { name: /US dollar/ }).check();   // as it was, for the other tests
    await currency.selectOption("USD");
    await page.getByRole("spinbutton", { name: "Professional price in US dollar" }).fill("10");
    await save.click();
    await expect(save).toBeDisabled();
    expect(await publicPrices()).toBe("USD 1000");
  });

  test("a vendor's sample is compared and scored", async ({ staffPage: page }) => {
    // The read of Overture is stood in for: it needs the internet and takes up to 40 seconds.
    await page.route("**/discovery/vendor-check/city", async (route) => {
      const { rows } = route.request().postDataJSON();
      await route.fulfill({ json: { coverage: null, results: rows.map((r: { line: number; name: string; place: string; phone: string }, i: number) => ({
        line: r.line, name: r.name, place: r.place, status: i ? "new" : "found", overture_name: i ? null : "Main Street Bakery",
        phone: i ? "vendor_only" : "same", email: "neither", vendor_phone: r.phone, overture_phone: i ? null : r.phone,
        vendor_email: null, overture_email: null, problems: [], adds: i > 0,
      })) } });
    });
    await page.getByRole("link", { name: "Discovery", exact: true }).click();
    await page.getByRole("link", { name: "Check a data vendor" }).click();
    await page.getByLabel(/Sample file/).setInputFiles({ name: "sample.csv", mimeType: "text/csv", buffer: Buffer.from(
      "Company Name,City,State,Phone\nMain Street Bakery,Springfield,IL,(217) 314-9435\nNew Bakery LLC,Springfield,IL,(217) 555-0142\n") });
    await page.getByLabel(/Price per business/).fill("0.40");
    await page.getByRole("button", { name: "Compare with Overture" }).click();
    await expect(page.getByText("50%", { exact: true })).toBeVisible();
    await expect(page.getByText("Too few to judge")).toBeVisible();
    await expect(page.getByText("would cost about 0.80, not 0.40")).toBeVisible();
    await expect(page.getByRole("row").filter({ hasText: "New Bakery LLC" })).toContainText("not listed");
  });

  test("a website is listed and its editor opens", async ({ staffPage: page, published }) => {
    await page.getByRole("link", { name: "Websites", exact: true }).click();
    await page.getByRole("link", { name: published.business_name, exact: true }).click();
    await expect(page.getByRole("heading", { level: 1, name: published.subdomain })).toBeVisible();
  });

  test("an admin adds a staff user, who can then sign in", async ({ staffPage: page, browser }) => {
    const email = `ops-${crypto.randomBytes(4).toString("hex")}@e2e.gumanext.dev`;
    const password = `Pw-${crypto.randomBytes(8).toString("hex")}!`;

    await page.getByRole("link", { name: "Users", exact: true }).click();
    await page.getByLabel("Email", { exact: true }).fill(email);
    await page.getByLabel("Name").fill("E2E Operator");
    await page.getByLabel("Starting password").fill(password);
    await page.getByRole("button", { name: "Add user" }).click();
    await expect(page.getByRole("row").filter({ hasText: email })).toBeVisible();

    // A separate browser session: the new user, not the admin who created them.
    const context = await browser.newContext();
    const fresh = await context.newPage();
    await fresh.goto(`${new URL(page.url()).origin}/login`);
    await fresh.getByLabel("Email or mobile number").fill(email);
    await fresh.getByLabel("Password").fill(password);
    await fresh.getByRole("button", { name: "Sign in" }).click();
    await expect(fresh.getByRole("heading", { name: "Overview" })).toBeVisible();
    await context.close();
  });
});

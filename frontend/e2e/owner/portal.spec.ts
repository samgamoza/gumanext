import { expect, test } from "../fixtures";
import { ClaimFlow } from "../pages/claim-flow";
import { Portal } from "../pages/portal";

const SECTIONS: [link: string, heading: string][] = [
  ["Online presence", "Online presence"],
  ["Domain & email", "Domain & email"],
  ["Leads & CRM", "Leads & CRM"],
  ["Bookings", "Bookings"],
  ["AI assistant", "AI assistant"],
  ["Automations", "Automations"],
  ["Integrations", "Integrations"],
];

test("every section of the owner portal opens for a new owner", async ({ page, draftFor, ownerOf, smsCode }, testInfo) => {
  test.skip(testInfo.project.name !== "desktop", "the sections are the same pages at any size; checked once");
  const draft = draftFor("portal");
  const owner = ownerOf(draft);
  const claim = new ClaimFlow(page);
  const portal = new Portal(page);
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));

  await claim.openPrivateLink(draft);
  await claim.askForTextCode(owner);
  await claim.submitCode(await smsCode(owner.phone), owner.password);
  await portal.expectHome(draft.business_name);

  for (const [link, heading] of SECTIONS) {
    await test.step(link, async () => {
      await portal.open(link);
      // A new owner is on the Free plan: a section either opens, or says which plan it comes with.
      await expect(page.getByRole("heading", { name: heading }).or(page.getByText(/^Available on /)).first()).toBeVisible();
    });
  }

  await test.step("the free plan's assistant shows its monthly allowance", async () => {
    await portal.open("AI assistant");
    await expect(page.getByText("free conversations answered")).toBeVisible();
    await expect(page.getByRole("progressbar", { name: "Free conversations used this month" })).toBeVisible();
    await expect(page.getByLabel(/Email me when the assistant answers/)).toBeChecked();
  });

  await test.step("with online payment on, a locked page's upgrade opens the payment page", async () => {
    // The payment provider is stood in for; the API answers the way it does with one configured.
    const asked: string[] = [];
    await page.route("**/customer/billing", async (route) => {
      await route.fulfill({ json: { ...(await (await route.fetch()).json()), online_payment: true } });
    });
    await page.route("**/customer/subscription", (route) => route.fulfill({ status: 402, json: { error: "payment_required", detail: "It starts when paid" } }));
    await page.route("**/customer/billing/checkout", async (route) => {
      asked.push(route.request().postDataJSON().plan);
      await route.fulfill({ status: 201, json: { checkout_url: "https://checkout.example.test/pay" } });
    });
    await page.route("https://checkout.example.test/**", (route) => route.fulfill({ contentType: "text/html", body: "<h1>Payment page</h1>" }));
    for (const [link, button] of [["Bookings", "Pay ₱1,849 and upgrade"], ["Online presence", "Pay ₱649 and upgrade"]]) {
      await portal.open(link);
      await page.getByRole("button", { name: button }).click();
      await expect(page.getByRole("heading", { name: "Payment page" })).toBeVisible();
      await page.goto("/portal");
      await portal.expectHome(draft.business_name);
    }
    expect(asked).toEqual(["business", "professional"]);
    await page.unrouteAll({ behavior: "wait" });
  });

  await test.step("without online payment, the same button changes the plan straight away", async () => {
    await page.reload();
    await portal.open("Bookings");
    await expect(page.getByText("₱1,849 a month")).toBeVisible();
    await page.getByRole("button", { name: "Upgrade to Business" }).click();
    await expect(page.getByText(/^Available on /)).toHaveCount(0);
    await expect(page.getByRole("heading", { name: "Bookings" }).first()).toBeVisible();
  });
  expect(errors, "no page threw an error").toEqual([]);
});

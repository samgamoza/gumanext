import { expect, test } from "../fixtures";
import { ClaimFlow } from "../pages/claim-flow";
import { Portal } from "../pages/portal";

const SECTIONS: [link: string, heading: string][] = [
  ["My Website", "My Website"],
  ["Customer Inquiries", "Customer Inquiries"],
  ["Customer Assistant", "Customer Assistant"],
  ["Bookings", "Bookings"],
  ["Automatic Follow-Ups", "Automatic Follow-Ups"],
  ["Business Insights", "Business Insights"],
  ["Subscription and Billing", "Subscription and Billing"],
  ["Settings", "Settings"],
];

test("every section of the owner portal opens for a new owner", async ({ page, draftFor, ownerOf, smsCode, emailLink, browser }, testInfo) => {
  test.slow(); // the whole pilot journey, from a new claim to a staff member at work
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

  await test.step("on the free plan, a customer's message is emailed, waits on the overview, and can be read", async () => {
    await portal.open("Overview");
    await expect(page.getByText(/^Nothing right now\./)).toBeVisible();
    const site = await page.locator("main a[target=_blank]").first().getAttribute("href");
    const customer = await browser.newPage();
    await customer.goto(new URL("contact/", site!).href);
    const form = customer.locator("form").filter({ has: customer.getByRole("button", { name: /send/i }) }).first();
    await form.getByLabel(/name/i).first().fill("Liza Reyes");
    await form.getByLabel(/email/i).first().fill("liza.reyes@e2e.gumanext.dev");
    await form.getByLabel(/message/i).first().fill("Are you open on Sunday?");
    await form.getByRole("button", { name: /send/i }).click();
    await expect(customer.getByText("Thank you! Your message has been sent.")).toBeVisible();
    await customer.close();
    // This owner signed in with a mobile number, so it goes to the business's own address.
    expect(await emailLink(draft.email, "/portal/")).toMatch(/\/portal\/leads$/);

    await page.reload();
    await expect(page.getByRole("heading", { name: "Waiting for you (1)" })).toBeVisible();
    await expect(page.getByText(/^Nothing right now\./)).toHaveCount(0);
    await expect(page.getByText("Are you open on Sunday?").first()).toBeVisible();
    await portal.open("Customer Inquiries");
    await expect(page.getByRole("heading", { name: "Customer Inquiries" })).toBeVisible();
    await expect(page.getByText("Are you open on Sunday?")).toBeVisible();
    await expect(page.getByRole("link", { name: "liza.reyes@e2e.gumanext.dev" })).toBeVisible();
    await expect(page.getByText("Available on Business")).toBeVisible();   // the customer list, not the messages
    await page.getByRole("button", { name: "Mark as done" }).click();
    await expect(page.getByText("Done", { exact: true })).toBeVisible();
    await expect(page.getByText("Are you open on Sunday?")).toBeVisible();
    await portal.open("Overview");
    await expect(page.getByText(/^Nothing right now\./)).toBeVisible();
  });

  await test.step("the free plan's assistant shows its monthly allowance", async () => {
    await portal.open("Customer Assistant");
    await expect(page.getByText("free conversations answered")).toBeVisible();
    await expect(page.getByRole("progressbar", { name: "Free conversations used this month" })).toBeVisible();
    await expect(page.getByLabel(/Email me when the assistant answers/)).toBeChecked();
    await expect(page.getByLabel(/^Save visitors' names.*under Recent conversations$/)).toBeVisible(); // no customer list here
  });

  await test.step("a saved change that visitors can't see yet is not called live", async () => {
    // The API answers as it does for a site that couldn't be updated and is tried again, for one where the tries
    // have run out, then for one that isn't published.
    // Nothing is really switched on.
    for (const [state, says] of [
      [{ site_waiting: true, site_retrying: true, site_live: true }, /^Your website doesn't show your latest change yet.*trying again automatically/],
      [{ site_waiting: true, site_retrying: false, site_live: true }, /^Your website doesn't show your latest change yet.*stopped trying.*Press Save to try again\.$/],
      [{ site_waiting: false, site_retrying: false, site_live: false }, "Saved. It will show once your website is online."],
    ] as const) {
      await page.route("**/customer/chatbot/settings", async (route) => {
        const settings = route.request().method() === "PUT" ? route.request().postDataJSON() : await (await route.fetch()).json();
        await route.fulfill({ json: { ...settings, ...state } });
      });
      await portal.open("Overview");
      await portal.open("Customer Assistant");
      await page.getByLabel(/^Assistant (on|off)$/).click();
      await expect(page.getByText(says)).toBeVisible();
      await expect(page.getByText("The assistant is live on your website.")).toHaveCount(0);
      await page.unrouteAll({ behavior: "wait" });
    }
  });

  await test.step("words and details that visitors can't see yet are saved, not published", async () => {
    const waiting = { site_waiting: true, site_retrying: false };
    for (const path of ["dashboard", "profile"]) {
      await page.route(`**/customer/${path}`, async (route) => {
        const answer = await (await route.fetch()).json();
        await route.fulfill({ json: { ...answer, website: { ...answer.website, ...waiting } } });
      });
    }
    await portal.open("Overview");
    await expect(page.getByText(/stopped trying.*To try again, open My Website/)).toBeVisible();
    await portal.open("My Website");
    await expect(page.getByText(/stopped trying.*Press Save to try again/)).toBeVisible();
    await page.getByRole("button", { name: "Save and publish" }).click();
    await expect(page.getByText("Saved. Your website doesn't show it yet.")).toHaveCount(1);
    await page.getByRole("button", { name: "Save details" }).click();
    await expect(page.getByText("Saved. Your website doesn't show it yet.")).toHaveCount(2);
    await page.unrouteAll({ behavior: "wait" });

    await page.reload();   // and as things really are: nothing failed, so both are on the website
    await page.getByRole("button", { name: "Save and publish" }).click();
    await expect(page.getByText("Saved and published.")).toBeVisible();
    await page.getByRole("button", { name: "Save details" }).click();
    await expect(page.getByText("Business details updated.")).toBeVisible();
    await expect(page.getByText(/^Your website doesn't show/)).toHaveCount(0);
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
    for (const [link, button] of [["Bookings", "Pay ₱1,849 and upgrade"], ["Business Insights", "Pay ₱649 and upgrade"]]) {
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

  await test.step("a domain that was switched but isn't on the website yet is not reported as an error, or as online", async () => {
    // Stood in for, as a real domain needs real DNS: one verified domain, for a site that couldn't be updated and
    // is tried again, then for one that staff took down.
    const domain = {
      id: "d1", domain: "e2e-example.ph", status: "verified", serve_website: false, verified_at: null,
      last_checked_at: null, last_error: null, records: [], email: null,
    };
    let site: Record<string, unknown> = {};
    await page.route("**/customer/domains", (route) => route.fulfill({ json: [domain] }));
    await page.route("**/customer/domains/d1/website", async (route) => {
      domain.serve_website = route.request().postDataJSON().serve_website;
      site = { site_waiting: true, site_retrying: true };
      await route.fulfill({ json: domain });
    });
    await page.route("**/customer/dashboard", async (route) => {
      const answer = await (await route.fetch()).json();
      await route.fulfill({ json: { ...answer, website: { ...answer.website, ...site } } });
    });
    const openDomains = async () => {
      await portal.open("Settings");
      await page.getByRole("link", { name: /Domain & email/ }).click();
    };
    await openDomains();
    const show = page.getByRole("checkbox", { name: /^Show my website at/ });
    await expect(show).not.toBeChecked();
    await expect(page.getByText(/^Your website doesn't show/)).toHaveCount(0);
    await show.click();
    await expect(show).toBeChecked();
    await expect(page.getByText(/^Your website doesn't show your latest change yet.*trying again automatically/)).toBeVisible();

    site = { status: "unpublished" };
    await openDomains();
    await expect(page.getByText("It will show there once your website is online.")).toBeVisible();
    await expect(page.getByRole("link", { name: "Open", exact: true })).toHaveCount(0);
    await page.unrouteAll({ behavior: "wait" });
    await portal.open("Bookings");
  });

  await test.step("an owner whose address leaves the time zone open chooses one, and moving off a wrong one asks first", async () => {
    // Stood in for: the seeded businesses are all in one time zone.
    const open = { timezone_choices: ["America/New_York", "America/Chicago", "America/Los_Angeles"], timezone_suggested: null, timezone_needs_choice: true };
    let zone: Record<string, unknown> = { ...open, timezone: "", upcoming_bookings: 0 };
    const saved: string[] = [];
    await page.route("**/customer/booking/settings", async (route) => {
      if (route.request().method() === "PUT") {
        saved.push(route.request().postDataJSON().timezone);
        zone = { ...zone, timezone: saved.at(-1), timezone_needs_choice: false };
        await route.fulfill({ json: { ...route.request().postDataJSON(), ...zone } });
        return;
      }
      await route.fulfill({ json: { ...(await (await route.fetch()).json()), ...zone } });
    });
    const save = page.getByRole("button", { name: "Save settings" });
    await page.goto("/portal/bookings");
    await expect(page.getByText(/^Choose your time zone and save before you turn booking on/)).toBeVisible();
    await page.getByLabel("Your time zone").selectOption({ label: "Central Time (Chicago)" });
    await expect(page.getByText("Opening hours (Central Time (Chicago))")).toBeVisible();
    await save.click();
    await expect.poll(() => saved).toEqual(["America/Chicago"]);
    await expect(page.getByText(/^Choose your time zone and save/)).toHaveCount(0);

    zone = { ...open, timezone: "Asia/Manila", timezone_suggested: "America/Chicago", upcoming_bookings: 2 };
    await page.reload();
    await expect(page.getByText(/^Your booking hours run on Philippine Standard Time/)).toBeVisible();
    await page.getByLabel("Your time zone").selectOption("America/Chicago");
    const asked: string[] = [];
    page.once("dialog", (dialog) => { asked.push(dialog.message()); void dialog.dismiss(); });
    await save.click();
    await expect.poll(() => asked.length).toBe(1);
    expect(asked[0]).toContain("You have 2 upcoming bookings. We won't move them");
    expect(saved).toHaveLength(1);
    await page.unrouteAll({ behavior: "wait" });
    await page.reload();
    await expect(page.getByLabel("Your time zone")).toHaveValue("Asia/Manila");
  });

  let manageLink = "";
  await test.step("the owner sets up bookings, and a visitor asks for a time in the website chat", async () => {
    await page.getByRole("button", { name: "Add service" }).click();
    await page.getByPlaceholder("Service name").fill("Haircut");
    await page.getByLabel("Confirmation").selectOption("manual");
    for (const day of await page.getByRole("checkbox", { name: "Open", exact: true }).all()) await day.check();
    await page.getByLabel(/^Online booking/).click();
    await expect(page.getByText("Customers can book on your contact page and in the chat.")).toBeVisible();
    await portal.open("Customer Assistant");
    await page.getByLabel(/^Assistant (on|off)$/).click();
    await expect(page.getByText("The assistant is live on your website.")).toBeVisible();
    await expect(page.getByLabel("Save visitors' names, phones and emails to Customer Inquiries")).toBeVisible();

    await portal.open("Overview");
    const site = await page.locator("main a[target=_blank]").first().getAttribute("href");
    for (const [timezoneId, told] of [["Asia/Manila", false], ["America/New_York", true]] as const) {
      const elsewhere = await browser.newPage({ timezoneId }); // whose clock the times are by, for someone on another
      await elsewhere.goto(new URL("contact/", site!).href);
      await expect(elsewhere.locator("form[data-booking]")).toBeVisible();
      await expect(elsewhere.getByText(/^Times are local to /)).toBeVisible({ visible: told });
      await elsewhere.close();
    }
    const visitor = await browser.newPage();
    visitor.on("pageerror", (error) => errors.push(error.message));
    await visitor.goto(site!);
    await visitor.getByRole("button", { name: "Chat with us" }).click();
    const say = async (text: string) => {
      await visitor.getByPlaceholder("Ask a question...").fill(text);
      await visitor.getByRole("button", { name: "Send", exact: true }).click();
    };
    const log = visitor.getByRole("log");
    await say("Do you have karaoke?");
    await expect(log.getByText(/not sure about that/i)).toBeVisible();
    await say("I'd like to book a haircut");
    await log.getByRole("button", { name: /^\w+day/ }).last().click();       // a day it offers
    await expect(log.getByText(/these times are free/)).toBeVisible();
    await log.getByRole("button", { name: /(AM|PM)$/ }).first().click();     // a time it offers
    await say("Ana Cruz, ana.cruz@e2e.gumanext.dev");
    await log.getByRole("button", { name: "Yes, send it" }).click();
    await expect(log.getByText(/isn't confirmed yet/)).toBeVisible();
    manageLink = (await log.getByRole("link", { name: "See, move or cancel this booking" }).getAttribute("href"))!;
    await visitor.close();
  });

  await test.step("the overview says what is waiting, and the owner approves and answers", async () => {
    await page.reload();
    await expect(page.getByRole("heading", { name: "Waiting for you (2)" })).toBeVisible();
    await page.getByRole("link", { name: "Approve or decline" }).click();
    await page.getByRole("button", { name: "Approve" }).click();
    await expect(page.getByRole("heading", { name: "Coming up (1)" })).toBeVisible();
    await expect(page.getByText(/9:00\sAM · Haircut/)).toBeVisible(); // the business's clock, not this browser's
    await portal.open("Customer Assistant");
    await page.getByLabel("Your answer to: Do you have karaoke?").fill("No, but we play good music.");
    await page.getByRole("button", { name: "Save answer" }).click();
    await expect(page.getByText("The assistant will use your answer from now on.")).toBeVisible();
    await expect(page.getByText(/^No questions waiting/)).toBeVisible();
  });

  await test.step("the customer moves the booking, which then waits for approval again", async () => {
    const customer = await browser.newPage();
    await customer.goto(manageLink);
    await customer.getByRole("button", { name: "Change time" }).click();
    const day = customer.getByLabel("New day");
    await day.fill((await day.getAttribute("max"))!);
    await customer.getByRole("group", { name: "Free times" }).getByRole("button").last().click();
    await customer.getByRole("button", { name: "Move my booking" }).click();
    await expect(customer.getByText(/^Your new time is sent/)).toBeVisible();
    await customer.close();
  });

  await test.step("someone the owner invites can work on bookings and inquiries, and nothing else", async () => {
    await portal.open("Settings");
    await page.getByLabel("Name", { exact: true }).fill("Bea Staff");
    await page.getByLabel("Email", { exact: true }).fill("bea@e2e.gumanext.dev");
    await page.getByRole("button", { name: "Send invitation" }).click();
    await expect(page.getByText(/^We emailed bea@/)).toBeVisible();
    const context = await browser.newContext();
    const staff = await context.newPage();
    await staff.goto(await emailLink("bea@e2e.gumanext.dev", "/join"));
    await staff.getByLabel(/^Password/).fill(owner.password);
    await staff.getByRole("button", { name: "Join and sign in" }).click();
    const theirs = new Portal(staff);
    await theirs.expectHome(draft.business_name);
    await expect(staff.getByRole("link", { name: "Subscription and Billing" })).toHaveCount(0);
    await theirs.open("Bookings");
    await expect(staff.getByRole("heading", { name: "Waiting for your approval (1)" })).toBeVisible();
    await expect(staff.getByRole("heading", { name: "Booking settings" })).toHaveCount(0);
    await staff.goto("/portal/billing");
    await expect(staff.getByText("Only the business owner can open this page.")).toBeVisible();
    await context.close();
  });

  await test.step("insights are counted from what just happened", async () => {
    await portal.open("Business Insights");
    await expect(page.getByText("1 booking came in.")).toBeVisible();
    await expect(page.getByText("Questions the business answered")).toBeVisible();
  });
  expect(errors, "no page threw an error").toEqual([]);
});

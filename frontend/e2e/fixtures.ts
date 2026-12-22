/**
 * Fixtures shared by every spec: the seeded stack, a draft website of the test's own, messages read back
 * from the API log, and a signed-in staff page.
 */
import { test as base, expect, type Page } from "@playwright/test";
import crypto from "node:crypto";
import { type Draft, type StackState, logMark, readState, waitForLog } from "./support/stack";

/**
 * Which seeded draft each data-changing test claims. A claimed website cannot be claimed again, so no two
 * tests share one. The phone project runs the owner specs a second time and gets its own set.
 */
const SLOTS = { smsClaim: 0, emailClaim: 1, signIn: 2, portal: 3 } as const;
const PER_PROJECT = 4;
/** The draft used by the one test that leaves a claim waiting for staff review. Desktop only. */
const REVIEW = 7;

export type Slot = keyof typeof SLOTS;

/** Someone claiming a website: their contact details and the password they choose. */
export type Owner = { name: string; phone: string; email: string; password: string };

type Fixtures = {
  stack: StackState;
  /** The draft reserved for `slot` in this project. */
  draftFor: (slot: Slot) => Draft;
  /** The draft whose claim is left waiting for review. */
  reviewDraft: Draft;
  /** A public, unclaimed website: the kind found by typing its address. No test claims it. */
  published: Draft;
  /** The real owner of `draft`: the contact on record for the business, with a fresh password. */
  ownerOf: (draft: Draft) => Owner;
  /** Somebody else: a made-up person whose contact details match no business. Different in every test. */
  stranger: Owner;
  /** Read the newest 6-digit code texted to `phone` since the test began. */
  smsCode: (phone: string) => Promise<string>;
  /** Read the link texted to `phone` since the test began. */
  smsLink: (phone: string, containing: string) => Promise<string>;
  /** Read the first link in the email sent to `to` since the test began. */
  emailLink: (to: string, containing: string) => Promise<string>;
  /** A page already signed in to the staff console. */
  staffPage: Page;
};

export const test = base.extend<Fixtures>({
  stack: async ({}, use) => { await use(readState()); },

  draftFor: async ({ stack }, use, testInfo) => {
    const offset = testInfo.project.name === "phone" ? PER_PROJECT : 0;
    await use((slot) => {
      const index = offset + SLOTS[slot];
      if (index >= REVIEW) throw new Error(`No draft left for "${slot}" in the ${testInfo.project.name} project`);
      return stack.drafts[index];
    });
  },

  reviewDraft: async ({ stack }, use) => { await use(stack.drafts[REVIEW]); },

  published: async ({ stack }, use) => { await use(stack.published); },

  ownerOf: async ({}, use) => {
    await use((draft) => ({
      name: `Owner of ${draft.business_name}`,
      phone: draft.phone,
      email: draft.email,
      password: `Pw-${crypto.randomBytes(8).toString("hex")}!`,
    }));
  },

  stranger: async ({}, use) => {
    const id = crypto.randomBytes(4).toString("hex");
    const digits = String(crypto.randomInt(0, 10_000_000)).padStart(7, "0");
    await use({
      name: `Stranger ${id}`,
      phone: `0918${digits}`,                       // a Philippine mobile number on no business's record
      email: `stranger-${id}@e2e.gumanext.dev`,
      password: `Pw-${crypto.randomBytes(8).toString("hex")}!`,
    });
  },

  smsCode: async ({}, use) => {
    const since = logMark();
    await use(async (phone) => {
      const text = await waitForLog(["SMS to=", phone.slice(-7)], since);
      const code = /verification code is (\d{6})/.exec(text)?.[1];
      if (!code) throw new Error(`No verification code in the text to ${phone}`);
      return code;
    });
  },

  smsLink: async ({}, use) => {
    const since = logMark();
    await use(async (phone, containing) => {
      const text = await waitForLog(["SMS to=", phone.slice(-7)], since);
      const link = text.split("\n")[0].split(/\s+/).find((word) => word.startsWith("http") && word.includes(containing));
      if (!link) throw new Error(`No link containing "${containing}" in the text to ${phone}`);
      return link;
    });
  },

  emailLink: async ({}, use) => {
    const since = logMark();
    await use(async (to, containing) => {
      const text = await waitForLog(["EMAIL to=", to], since);
      const link = text.split(/\s+/).find((word) => word.startsWith("http") && word.includes(containing));
      if (!link) throw new Error(`No link containing "${containing}" in the email to ${to}`);
      return link;
    });
  },

  staffPage: async ({ page, stack }, use) => {
    await page.goto("/login");
    await page.getByLabel("Email or mobile number").fill(stack.staff.email);
    await page.getByLabel("Password").fill(stack.staff.password);
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page.getByRole("heading", { name: "Overview" })).toBeVisible();
    await use(page);
  },
});

export { expect };

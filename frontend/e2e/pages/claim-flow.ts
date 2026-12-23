import { expect, type Locator, type Page } from "@playwright/test";
import type { Draft } from "../support/stack";
import type { Owner } from "../fixtures";

/**
 * The claim form, wherever it appears: on a private claim link (/start/<token>) or on the page an owner
 * reaches by typing their website address (/claim/<subdomain>).
 */
export class ClaimFlow {
  readonly form: Locator;
  readonly continueButton: Locator;
  readonly codeInput: Locator;
  readonly passwordInput: Locator;

  constructor(readonly page: Page) {
    // Step one, picked out by its heading: the page also holds a "take this site down" form with a name field.
    this.form = page.locator("form").filter({ has: page.getByRole("heading", { name: "Claim your website" }) });
    this.continueButton = this.form.getByRole("button", { name: "Continue" });
    this.codeInput = page.getByLabel("6-digit code");
    this.passwordInput = page.getByLabel("Choose a password");
  }

  async openPrivateLink(draft: Draft) {
    await this.page.goto(`/start/${draft.token}`);
    await expect(this.page.getByRole("heading", { name: `Your website is ready, ${draft.business_name}` })).toBeVisible();
  }

  async openByAddress(draft: Draft) {
    await this.page.goto(`/claim/${draft.subdomain}`);
    await expect(this.page.getByRole("heading", { name: `Claim ${draft.business_name}` })).toBeVisible();
  }

  async askForTextCode(owner: Owner) {
    await this.form.getByLabel("Your name").fill(owner.name);
    await this.form.getByRole("radio", { name: /Text me a code/ }).check();
    await this.form.getByLabel("Your mobile number").fill(owner.phone);
    await this.continueButton.click();
    await expect(this.page.getByRole("heading", { name: "Enter your code" })).toBeVisible();
  }

  async askForEmailLink(owner: Owner) {
    await this.form.getByLabel("Your name").fill(owner.name);
    await this.form.getByRole("radio", { name: /Email me a link/ }).check();
    await this.form.getByLabel("Your email").fill(owner.email);
    await this.continueButton.click();
    await expect(this.page.getByRole("heading", { name: "Check your email" })).toBeVisible();
  }

  async submitCode(code: string, password: string) {
    await this.codeInput.fill(code);
    await this.passwordInput.fill(password);
    await this.page.getByRole("button", { name: /Publish my website|Claim my website|Confirm my claim/ }).click();
  }
}

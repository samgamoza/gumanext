import type { Page } from "@playwright/test";

export class SignIn {
  constructor(readonly page: Page) {}

  async goto() {
    await this.page.goto("/login");
  }

  async signIn(identifier: string, password: string) {
    await this.page.getByLabel("Email or mobile number").fill(identifier);
    await this.page.getByLabel("Password").fill(password);
    await this.page.getByRole("button", { name: "Sign in" }).click();
  }
}

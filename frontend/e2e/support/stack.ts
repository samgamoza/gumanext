/**
 * The addresses and files of the end-to-end test stack, shared by the Playwright config, the script that
 * starts the API, and the tests.
 *
 * The stack is its own world: its own ports, its own SQLite database and its own Next.js build folder, so a
 * test run never touches a dev server or a preview you have open.
 */
import fs from "node:fs";
import path from "node:path";

export const WEB_PORT = Number(process.env.E2E_WEB_PORT ?? 3021);
export const API_PORT = Number(process.env.E2E_API_PORT ?? 8021);
export const WEB_URL = `http://localhost:${WEB_PORT}`;
export const API_URL = `http://localhost:${API_PORT}`;

export const FRONTEND_DIR = path.resolve(__dirname, "..", "..");
export const REPO_DIR = path.resolve(FRONTEND_DIR, "..");
export const BACKEND_DIR = path.join(REPO_DIR, "backend");
export const TMP_DIR = path.join(FRONTEND_DIR, "e2e", ".tmp");
export const STATE_FILE = path.join(TMP_DIR, "state.json");
export const API_LOG = path.join(TMP_DIR, "api.log");

/** A private draft website seeded for the run, with a private claim link issued for it. */
export type Draft = {
  subdomain: string;
  business_name: string;
  token: string;
  /** The mobile number and email on record for the business: claiming with them proves ownership. */
  phone: string;
  email: string;
};

/** What the API start script recorded about the stack it built. */
export type StackState = {
  staff: { email: string; password: string };
  drafts: Draft[];
  /** One website that is already public and unclaimed, the kind an owner can look up by its address. */
  published: Draft;
};

export function readState(): StackState {
  return JSON.parse(fs.readFileSync(STATE_FILE, "utf-8")) as StackState;
}

/**
 * Wait for a line in the API's log that contains every one of `needles`, written after `sinceBytes`, and
 * return the text from the newest such line on.
 *
 * The stack sends email and SMS with the "console" senders, which write each message to the log. Reading it
 * is how a test gets a verification code or a claim link, the way an owner would get it on their phone.
 */
export async function waitForLog(needles: string[], sinceBytes = 0, timeoutMs = 15_000): Promise<string> {
  const deadline = Date.now() + timeoutMs;
  for (;;) {
    const text = fs.readFileSync(API_LOG, "utf-8").slice(sinceBytes);
    const lines = text.split("\n");
    const at = lines.findLastIndex((line) => needles.every((needle) => line.includes(needle)));   // the newest
    if (at >= 0) return lines.slice(at).join("\n");
    if (Date.now() > deadline) throw new Error(`No log line with ${JSON.stringify(needles)} within ${timeoutMs} ms`);
    await new Promise((resolve) => setTimeout(resolve, 200));
  }
}

/** Where the log ends now: pass it to `waitForLog` to ignore everything already written. */
export function logMark(): number {
  return fs.statSync(API_LOG).size;
}

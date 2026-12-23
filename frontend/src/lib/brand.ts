/**
 * The product's public name, tagline and the domain its websites live on, in one place.
 *
 * Everything an owner reads takes these from here, so a rename or a new domain is one line (or one environment
 * variable), not a search through the pages. The name and the domain are separate on purpose: they can change
 * independently.
 */
export const BRAND = process.env.NEXT_PUBLIC_BRAND_NAME ?? "GumaNext";
export const TAGLINE = "The Next Step for Every Business";
/** Where claimed websites are served, e.g. `my-shop.<SITE_DOMAIN>`. Not final: set NEXT_PUBLIC_SITE_DOMAIN. */
export const SITE_DOMAIN = process.env.NEXT_PUBLIC_SITE_DOMAIN ?? "gumanext.dev";
/** How an owner reaches a person, e.g. "help@example.com" or "0917 000 0000". Pages say nothing while it is empty. */
export const SUPPORT_CONTACT = process.env.NEXT_PUBLIC_SUPPORT_CONTACT ?? "";
/** How long our team takes to check a claim, e.g. "one working day". Pages promise no time while it is empty. */
export const CLAIM_REVIEW_TIME = process.env.NEXT_PUBLIC_CLAIM_REVIEW_TIME ?? "";

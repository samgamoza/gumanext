/**
 * The product's public name, tagline and the domain its websites live on, in one place.
 *
 * Everything an owner reads takes these from here, so a rename or a new domain is one line (or one environment
 * variable), not a search through the pages. The name and the domain are separate on purpose: they can change
 * independently. The staff console keeps its own name.
 */
export const BRAND = process.env.NEXT_PUBLIC_BRAND_NAME ?? "GumaNext";
export const TAGLINE = "The Next Step for Every Business";
/** Where claimed websites are served, e.g. `my-shop.<SITE_DOMAIN>`. Not final: set NEXT_PUBLIC_SITE_DOMAIN. */
export const SITE_DOMAIN = process.env.NEXT_PUBLIC_SITE_DOMAIN ?? "gumanext.dev";

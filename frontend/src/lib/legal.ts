import { BRAND, SUPPORT_CONTACT } from "@/lib/brand";

/**
 * Who stands behind the privacy notice and the terms. Set these at build time once they are settled; until a lawyer
 * has approved the text and LEGAL_REVIEWED_ON holds the date, both pages say they are drafts, search engines are told
 * to skip them, and nothing on the site asks an owner to agree to them. See docs/LEGAL_PAGES.md.
 */
export const LEGAL_NAME = process.env.NEXT_PUBLIC_LEGAL_NAME || BRAND;
export const LEGAL_ADDRESS = process.env.NEXT_PUBLIC_LEGAL_ADDRESS ?? "";
/** The day the reviewed text takes effect, e.g. "15 January 2027". */
export const LEGAL_REVIEWED_ON = process.env.NEXT_PUBLIC_LEGAL_REVIEWED_ON ?? "";
export const LEGAL_CONTACT = SUPPORT_CONTACT;

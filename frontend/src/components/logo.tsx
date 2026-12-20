import Image from "next/image";
import Link from "next/link";

// Brand assets live in public/brand/. Owners see the GumaWeb wordmark; the staff console keeps the Gumazeus mark.

/** The GumaWeb wordmark for everything owners see (claim pages, portal, sign-in). Use on light surfaces. */
export function BrandLogo({ href = "/", size = "md", priority = true }: { href?: string; size?: "md" | "lg"; priority?: boolean }) {
  return <GumaWebLogo href={href} height={size === "lg" ? 34 : 26} priority={priority} />;
}

/** Compact mark plus name, used by the staff console. */
export function Logo({ href = "/" }: { href?: string }) {
  return (
    <Link href={href} className="inline-flex items-center gap-2 font-semibold tracking-tight">
      <Image src="/brand/gumazeus-mark.png" alt="" width={24} height={24} className="size-6" aria-hidden="true" />
      Gumazeus
    </Link>
  );
}

/** The GumaWeb wordmark (public/brand/gumaweb-logo.png, dark lettering on transparent). Needs a light surface. */
export function GumaWebLogo({ href = "/", height = 26, priority = true }: { href?: string; height?: number; priority?: boolean }) {
  return (
    <Link href={href} aria-label="GumaWeb home" className="inline-flex shrink-0 items-center rounded-md">
      <Image src="/brand/gumaweb-logo.png" alt="GumaWeb" width={Math.round((height * 880) / 120)} height={height}
        priority={priority} className="block max-w-none" />
    </Link>
  );
}

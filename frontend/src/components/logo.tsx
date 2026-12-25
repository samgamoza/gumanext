import Link from "next/link";
import { BRAND } from "@/lib/brand";

// Brand assets live in public/brand/. Owners see the product's wordmark (cut from the supplied artwork, without
// its tagline, which the pages set as real text). The staff console uses the same wordmark, smaller.
const WORDMARK = { w: 996, h: 160 };

/** The wordmark for everything owners see. `on="dark"` uses the light-lettered version for dark surfaces. */
export function BrandLogo({ href = "/", size = "md", on = "light" }: {
  href?: string; size?: "sm" | "md" | "lg"; on?: "light" | "dark";
}) {
  const height = { sm: 22, md: 28, lg: 38 }[size];
  return (
    <Link href={href} prefetch={false} aria-label={`${BRAND} home`} className="inline-flex min-h-11 shrink-0 items-center rounded-md">
      <span aria-hidden="true" className={`gw-logo block ${on === "dark" ? "text-white" : "text-ube-900"}`}
        style={{ height, width: Math.round((height * WORDMARK.w) / WORDMARK.h) }} />
    </Link>
  );
}

/** The staff console's logo: the same wordmark, at sidebar size. */
export function Logo({ href = "/", on }: { href?: string; on?: "light" | "dark" }) {
  return <BrandLogo href={href} size="sm" on={on} />;
}

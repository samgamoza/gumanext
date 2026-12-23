import Image from "next/image";
import Link from "next/link";
import { BRAND } from "@/lib/brand";

// Brand assets live in public/brand/. Owners see the product's wordmark (cut from the supplied artwork, without
// its tagline, which the pages set as real text). The staff console uses the same wordmark, smaller.
const WORDMARK = { w: 996, h: 160 };

/** The wordmark for everything owners see. `on="dark"` uses the light-lettered version for dark surfaces. */
export function BrandLogo({ href = "/", size = "md", on = "light", priority = true }: {
  href?: string; size?: "sm" | "md" | "lg"; on?: "light" | "dark"; priority?: boolean;
}) {
  const height = { sm: 22, md: 28, lg: 38 }[size];
  return (
    <Link href={href} prefetch={false} aria-label={`${BRAND} home`} className="inline-flex min-h-11 shrink-0 items-center rounded-md">
      <Image src={on === "dark" ? "/brand/gumanext-logo-on-dark.png" : "/brand/gumanext-logo.png"} alt={BRAND}
        width={Math.round((height * WORDMARK.w) / WORDMARK.h)} height={height} priority={priority} className="block max-w-none" />
    </Link>
  );
}

/** The staff console's logo: the same wordmark, at sidebar size. */
export function Logo({ href = "/" }: { href?: string }) {
  return <BrandLogo href={href} size="sm" />;
}

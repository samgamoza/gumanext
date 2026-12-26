import Link from "next/link";
import { BRAND } from "@/lib/brand";

// Cut from the supplied artwork, without its tagline, which can't be read at these sizes. The artwork is made for dark
// surfaces: on light ones "Guma" is dark blue instead of white, and "Next" our button blue instead of cyan.
const LOGO = { light: "/brand/gumanext-logo.webp", dark: "/brand/gumanext-logo-on-dark.webp", w: 788, h: 128 };

/** The logo for everything owners see. `on` is the surface it stands on. */
export function BrandLogo({ href = "/", size = "md", on = "light" }: {
  href?: string; size?: "sm" | "md" | "lg"; on?: "light" | "dark";
}) {
  const height = { sm: 22, md: 28, lg: 38 }[size];
  return (
    <Link href={href} prefetch={false} aria-label={`${BRAND} home`} className="inline-flex min-h-11 shrink-0 items-center rounded-md">
      {/* eslint-disable-next-line @next/next/no-img-element -- already small, and first on every page */}
      <img src={LOGO[on]} alt="" height={height} width={Math.round((height * LOGO.w) / LOGO.h)} />
    </Link>
  );
}

/** The staff console's logo: the same one, at sidebar size. */
export function Logo({ href = "/", on }: { href?: string; on?: "light" | "dark" }) {
  return <BrandLogo href={href} size="sm" on={on} />;
}

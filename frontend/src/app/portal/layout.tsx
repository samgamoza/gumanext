"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { AuthGuard, useUser } from "@/components/auth-guard";
import { BrandLogo } from "@/components/logo";
import { Button, cx } from "@/components/ui";
import { api, logout } from "@/lib/api";
import type { FeatureAccess } from "@/lib/types";

const NAV = [
  { href: "/portal", label: "Website" },
  { href: "/portal/presence", label: "Online presence" },
  { href: "/portal/domains", label: "Domain & email" },
  { href: "/portal/leads", label: "Leads & CRM" },
  { href: "/portal/bookings", label: "Bookings" },
  { href: "/portal/assistant", label: "AI assistant" },
  // Not sold yet: only shown to an owner whose plan has it.
  { href: "/portal/receptionist", label: "Receptionist", feature: "voice_receptionist" },
  { href: "/portal/automations", label: "Automations" },
  { href: "/portal/integrations", label: "Integrations" },
];

function Shell({ children }: { children: React.ReactNode }) {
  const user = useUser();
  const pathname = usePathname();
  const [features, setFeatures] = useState<FeatureAccess["features"]>({});
  useEffect(() => { api<FeatureAccess>("/customer/features").then((a) => setFeatures(a.features)).catch(() => {}); }, []);
  // Keep the current section's tab in sight when the row scrolls on a phone.
  useEffect(() => {
    document.querySelector('nav[aria-label="Portal"] [aria-current="page"]')?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [pathname]);
  return (
    <div className="min-h-dvh">
      <header className="border-b border-line bg-white">
        <div className="mx-auto flex max-w-5xl items-center justify-between px-5 py-3.5">
          <BrandLogo href="/portal" />
          <div className="flex items-center gap-3 text-sm text-stone-600">
            <span className="hidden sm:inline">{user.email}</span>
            <Button size="sm" variant="ghost" onClick={() => logout()}>Sign out</Button>
          </div>
        </div>
        {/* On phones the sections scroll sideways; the faded edge shows there are more. */}
        <nav className="mx-auto flex max-w-5xl gap-1 overflow-x-auto overflow-y-hidden px-5 [scrollbar-width:none] max-sm:pr-12 max-sm:[mask-image:linear-gradient(to_right,black_85%,transparent)]" aria-label="Portal">
          {NAV.filter((item) => !item.feature || features[item.feature]).map((item) => {
            const active = item.href === "/portal" ? pathname === "/portal" : pathname.startsWith(item.href);
            return (
              <Link key={item.href} href={item.href} aria-current={active ? "page" : undefined} className={cx(
                "-mb-px inline-flex items-center whitespace-nowrap border-b-2 px-3 py-2.5 text-sm font-medium max-sm:min-h-11",
                active ? "border-brand-600 text-ink" : "border-transparent text-stone-500 hover:text-ink",
              )}>{item.label}</Link>
            );
          })}
        </nav>
      </header>
      <main className="mx-auto max-w-5xl px-5 py-8">{children}</main>
    </div>
  );
}

export default function PortalLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="theme-gn">
      <AuthGuard roles={["customer"]}>
        <Shell>{children}</Shell>
      </AuthGuard>
    </div>
  );
}

"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { AuthGuard, useUser } from "@/components/auth-guard";
import { BrandLogo } from "@/components/logo";
import { PortalAccessProvider, usePortalAccess } from "@/components/portal-access";
import { Button, cx } from "@/components/ui";
import { logout } from "@/lib/api";

/** `staff`: also for people the owner invited. The rest is the owner's. */
const NAV: { href: string; label: string; staff?: boolean; also?: string[] }[] = [
  { href: "/portal", label: "Overview", staff: true },
  { href: "/portal/website", label: "My Website" },
  { href: "/portal/leads", label: "Customer Inquiries", staff: true },
  { href: "/portal/assistant", label: "Customer Assistant", staff: true },
  { href: "/portal/bookings", label: "Bookings", staff: true },
  { href: "/portal/automations", label: "Automatic Follow-Ups" },
  { href: "/portal/insights", label: "Business Insights", staff: true },
  { href: "/portal/billing", label: "Subscription and Billing" },
  { href: "/portal/settings", label: "Settings", also: ["/portal/presence", "/portal/domains", "/portal/integrations", "/portal/receptionist"] },
];

function Shell({ children }: { children: React.ReactNode }) {
  const user = useUser();
  const { owner } = usePortalAccess();
  const pathname = usePathname();
  const [open, setOpen] = useState(false); // the menu on phones; always there on wider screens
  useEffect(() => setOpen(false), [pathname]);

  const items = NAV.filter((item) => owner || item.staff);
  const isActive = (item: (typeof NAV)[number]) =>
    item.href === "/portal" ? pathname === "/portal" : [item.href, ...(item.also ?? [])].some((h) => pathname.startsWith(h));
  const current = items.find(isActive);
  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[240px_minmax(0,1fr)]">
      <header className="border-b border-line bg-white lg:sticky lg:top-0 lg:flex lg:h-dvh lg:flex-col lg:border-b-0 lg:border-r">
        <div className="flex items-center justify-between gap-3 px-5 py-3.5 lg:py-5">
          <BrandLogo href="/portal" />
          <button type="button" aria-expanded={open} aria-controls="portal-menu" onClick={() => setOpen(!open)}
            className="inline-flex min-h-11 items-center gap-2 rounded-lg border border-line px-3 text-sm font-medium lg:hidden">
            <svg viewBox="0 0 20 20" aria-hidden="true" className="size-4" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round">
              {open ? <path d="m5 5 10 10M15 5 5 15" /> : <path d="M3 6h14M3 10h14M3 14h14" />}
            </svg>
            Menu
          </button>
        </div>
        <div id="portal-menu" className={cx("lg:flex lg:min-h-0 lg:flex-1 lg:flex-col", !open && "max-lg:hidden")}>
          <nav aria-label="Portal" className="grid content-start gap-0.5 px-3 pb-3 lg:min-h-0 lg:flex-1 lg:overflow-y-auto">
            {items.map((item) => (
              <Link key={item.href} href={item.href} aria-current={item === current ? "page" : undefined} className={cx(
                "flex min-h-11 items-center rounded-lg px-3 text-sm font-medium lg:min-h-10",
                item === current ? "bg-mango-400 text-ink" : "text-stone-700 hover:bg-stone-100 hover:text-ink",
              )}>{item.label}</Link>
            ))}
          </nav>
          <div className="flex items-center justify-between gap-3 border-t border-line px-5 py-3 text-sm text-stone-600 lg:grid lg:justify-items-start lg:gap-1">
            <span className="min-w-0 max-w-full truncate">{user.email}</span>
            <Button size="sm" variant="ghost" className="lg:-ml-3" onClick={() => logout()}>Sign out</Button>
          </div>
        </div>
      </header>
      <main className="mx-auto w-full min-w-0 max-w-5xl px-5 py-8 lg:px-8">{children}</main>
    </div>
  );
}

export default function PortalLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="theme-gn">
      <AuthGuard roles={["customer"]}>
        <PortalAccessProvider>
          <Shell>{children}</Shell>
        </PortalAccessProvider>
      </AuthGuard>
    </div>
  );
}

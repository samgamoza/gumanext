"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { AuthGuard, useUser } from "@/components/auth-guard";
import { Icon, type IconName } from "@/components/icons";
import { BrandLogo } from "@/components/logo";
import { PortalAccessProvider, usePortalAccess } from "@/components/portal-access";
import { cx } from "@/components/ui";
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

const ICONS: Record<string, IconName> = {
  "/portal": "home", "/portal/website": "site", "/portal/leads": "mail", "/portal/assistant": "chat", "/portal/bookings": "calendar",
  "/portal/automations": "repeat", "/portal/insights": "chart", "/portal/billing": "card", "/portal/settings": "sliders",
};

/** The four an owner opens most, always in reach of a thumb. The rest are under "More". */
const TABS: Record<string, string> = { "/portal": "Overview", "/portal/leads": "Inquiries", "/portal/bookings": "Bookings", "/portal/assistant": "Assistant" };

function Shell({ children }: { children: React.ReactNode }) {
  const user = useUser();
  const { owner } = usePortalAccess();
  const pathname = usePathname();
  const [open, setOpen] = useState(false); // the "More" sheet on phones; wider screens show every section
  useEffect(() => setOpen(false), [pathname]);
  useEffect(() => {
    if (!open) return;
    const close = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(false); };
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, [open]);

  const items = NAV.filter((item) => owner || item.staff);
  const isActive = (item: (typeof NAV)[number]) =>
    item.href === "/portal" ? pathname === "/portal" : [item.href, ...(item.also ?? [])].some((h) => pathname.startsWith(h));
  const current = items.find(isActive);
  const more = items.filter((item) => !TABS[item.href]);
  const account = (
    <>
      <span className="min-w-0 max-w-full truncate">{user.email}</span>
      <button type="button" onClick={() => logout()} className="inline-flex min-h-11 items-center rounded-full font-semibold underline-offset-4 hover:underline">Sign out</button>
    </>
  );
  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[288px_minmax(0,1fr)]">
      <a href="#content" className="sr-only z-50 rounded-md bg-white px-4 py-3 font-semibold text-ube-900 focus:not-sr-only focus:fixed focus:left-4 focus:top-4">Skip to content</a>
      <header className="gw-rail bg-night text-white max-lg:px-5 max-lg:pb-8 max-lg:pt-2 lg:sticky lg:top-3 lg:ml-3 lg:flex lg:h-[calc(100dvh-1.5rem)] lg:flex-col lg:overflow-hidden lg:rounded-2xl">
        <div className="lg:px-6 lg:pb-5 lg:pt-6"><BrandLogo href="/portal" on="dark" /></div>
        <nav aria-label="Portal" className="hidden content-start gap-1 px-3 lg:grid lg:min-h-0 lg:flex-1 lg:overflow-y-auto">
          {items.map((item) => (
            <Link key={item.href} href={item.href} aria-current={item === current ? "page" : undefined} className={cx(
              "flex min-h-11 items-center gap-3 rounded-md px-4 font-medium",
              item === current ? "bg-white text-ube-900" : "text-ube-100 hover:bg-white/10 hover:text-white",
            )}><Icon name={ICONS[item.href]} />{item.label}</Link>
          ))}
        </nav>
        <div className="hidden px-7 py-4 text-sm text-ube-100 lg:grid lg:justify-items-start">{account}</div>
      </header>

      <main id="content" tabIndex={-1} className="mx-auto w-full min-w-0 outline-none max-w-[84rem] rounded-t-3xl bg-paper px-3 pb-32 max-lg:min-h-[calc(100dvh-3rem)] pt-3 max-lg:relative max-lg:-mt-6 sm:px-6 lg:bg-transparent lg:pb-12 lg:pr-6 lg:pt-3">{children}</main>

      {open && <button type="button" aria-label="Close the menu" tabIndex={-1} onClick={() => setOpen(false)} className="gw-fade fixed inset-0 z-30 bg-ube-950/50 lg:hidden" />}
      <div className="gw-tabs pointer-events-none fixed inset-x-3 bottom-0 z-40 lg:hidden"><div className="pointer-events-auto overflow-hidden rounded-2xl bg-ube-900 text-white shadow-[0_10px_30px_-8px_rgb(2_16_50/0.6)]">
        <div id="portal-more" hidden={!open} className="gw-enter border-b border-white/15 px-3 py-3">
          <nav aria-label="More sections" className="grid gap-1">
            {more.map((item) => (
              <Link key={item.href} href={item.href} aria-current={item === current ? "page" : undefined}
                className={cx("flex min-h-12 items-center gap-3 rounded-xl px-4 text-lg font-medium", item === current ? "bg-white text-ube-900" : "hover:bg-ube-800")}>
                <Icon name={ICONS[item.href]} />{item.label}
              </Link>
            ))}
          </nav>
          <div className="mt-2 flex items-center justify-between gap-3 px-4 text-ube-100">{account}</div>
        </div>
        <nav aria-label="Main sections" className="grid auto-cols-fr grid-flow-col">
          {items.filter((item) => TABS[item.href]).map((item) => (
            <Link key={item.href} href={item.href} aria-current={item === current ? "page" : undefined}
              className={cx("flex min-h-16 flex-col items-center justify-center gap-1 text-[0.8125rem] font-semibold", item === current && !open ? "text-white" : "text-ube-200")}>
              <span className={cx("grid h-7 w-14 place-items-center rounded-full", item === current && !open && "bg-white text-ube-900")}><Icon name={ICONS[item.href]} /></span>{TABS[item.href]}
            </Link>
          ))}
          <button type="button" aria-expanded={open} aria-controls="portal-more" onClick={() => setOpen(!open)}
            className={cx("flex min-h-16 flex-col items-center justify-center gap-1 text-[0.8125rem] font-semibold", open || (current && !TABS[current.href]) ? "text-white" : "text-ube-200")}>
            <span className={cx("grid h-7 w-14 place-items-center rounded-full", (open || (current && !TABS[current.href])) && "bg-white text-ube-900")}>
              <Icon name={open ? "close" : "menu"} />
            </span>More
          </button>
        </nav>
      </div></div>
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

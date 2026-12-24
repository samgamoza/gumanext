"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { AuthGuard, useUser } from "@/components/auth-guard";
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

/** One line icon for each section, 20 by 20. */
const ICONS: Record<string, string> = {
  "/portal": "M3 9.5 10 3l7 6.5V17h-4.5v-4.5h-5V17H3z",
  "/portal/website": "M2.5 4h15v12h-15zM2.5 7.5h15M5 5.8h.01",
  "/portal/leads": "M3 4h14v12H3zM3 5l7 6 7-6",
  "/portal/assistant": "M3 4h14v9.5H9L5.5 17v-3.5H3zM7 8.8h.01M10 8.8h.01M13 8.8h.01",
  "/portal/bookings": "M3 4.5h14V17H3zM3 8.5h14M7 2.5v4M13 2.5v4",
  "/portal/automations": "M16.5 10a6.5 6.5 0 1 1-2-4.7M16.5 2.5v3.8h-3.8",
  "/portal/insights": "M3 17h14M5.5 14v-4M10 14V5M14.5 14V8",
  "/portal/billing": "M2.5 5h15v10.500h-15zM2.500 8.500h15M5.500 12.500h3",
  "/portal/settings": "M3 6h7M14 6h3M3 14h3M10 14h7M12 4v4M8 12v4",
};
function Icon({ href }: { href: string }) {
  return <svg viewBox="0 0 20 20" aria-hidden="true" className="size-5 shrink-0" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d={ICONS[href]} /></svg>;
}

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
    <div className="min-h-dvh lg:grid lg:grid-cols-[276px_minmax(0,1fr)]">
      <header className="max-lg:px-5 max-lg:pt-2 lg:sticky lg:top-0 lg:flex lg:h-dvh lg:flex-col">
        <div className="lg:px-7 lg:pb-5 lg:pt-7"><BrandLogo href="/portal" /></div>
        <nav aria-label="Portal" className="hidden content-start gap-1 px-3 lg:grid lg:min-h-0 lg:flex-1 lg:overflow-y-auto">
          {items.map((item) => (
            <Link key={item.href} href={item.href} aria-current={item === current ? "page" : undefined} className={cx(
              "flex min-h-11 items-center gap-3 rounded-md px-4 font-medium",
              item === current ? "bg-ube-900 text-white" : "text-stone-700 hover:bg-white hover:text-ube-900",
            )}><Icon href={item.href} />{item.label}</Link>
          ))}
        </nav>
        <div className="hidden px-7 py-4 text-sm text-stone-600 lg:grid lg:justify-items-start">{account}</div>
      </header>

      <main className="mx-auto w-full min-w-0 max-w-[84rem] px-3 pb-32 pt-3 sm:px-6 lg:pb-12 lg:pl-2 lg:pr-8 lg:pt-6">{children}</main>

      {open && <button type="button" aria-label="Close the menu" tabIndex={-1} onClick={() => setOpen(false)} className="gw-fade fixed inset-0 z-30 bg-ube-950/50 lg:hidden" />}
      <div className="gw-tabs pointer-events-none fixed inset-x-3 bottom-0 z-40 lg:hidden"><div className="pointer-events-auto overflow-hidden rounded-2xl bg-ube-900 text-white shadow-[0_10px_30px_-8px_rgb(27_10_42/0.6)]">
        <div id="portal-more" hidden={!open} className="gw-enter border-b border-white/15 px-3 py-3">
          <nav aria-label="More sections" className="grid gap-1">
            {more.map((item) => (
              <Link key={item.href} href={item.href} aria-current={item === current ? "page" : undefined}
                className={cx("flex min-h-12 items-center gap-3 rounded-xl px-4 text-lg font-medium", item === current ? "bg-white text-ube-900" : "hover:bg-ube-800")}>
                <Icon href={item.href} />{item.label}
              </Link>
            ))}
          </nav>
          <div className="mt-2 flex items-center justify-between gap-3 px-4 text-ube-100">{account}</div>
        </div>
        <nav aria-label="Main sections" className="grid auto-cols-fr grid-flow-col">
          {items.filter((item) => TABS[item.href]).map((item) => (
            <Link key={item.href} href={item.href} aria-current={item === current ? "page" : undefined}
              className={cx("flex min-h-16 flex-col items-center justify-center gap-1 text-[0.8125rem] font-semibold", item === current && !open ? "text-white" : "text-ube-200")}>
              <span className={cx("grid h-7 w-14 place-items-center rounded-full", item === current && !open && "bg-white text-ube-900")}><Icon href={item.href} /></span>{TABS[item.href]}
            </Link>
          ))}
          <button type="button" aria-expanded={open} aria-controls="portal-more" onClick={() => setOpen(!open)}
            className={cx("flex min-h-16 flex-col items-center justify-center gap-1 text-[0.8125rem] font-semibold", open || (current && !TABS[current.href]) ? "text-white" : "text-ube-200")}>
            <span className={cx("grid h-7 w-14 place-items-center rounded-full", (open || (current && !TABS[current.href])) && "bg-white text-ube-900")}>
              <svg viewBox="0 0 20 20" aria-hidden="true" className="size-5" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round"><path d={open ? "m5 5 10 10M15 5 5 15" : "M3 5.500h14M3 10h14M3 14.500h14"} /></svg>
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

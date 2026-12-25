"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { AuthGuard, useUser } from "@/components/auth-guard";
import { Icon } from "@/components/icons";
import { Logo } from "@/components/logo";
import { Badge, cx } from "@/components/ui";
import { logout } from "@/lib/api";

/** In the order the work happens: find a business, build its site, reach its owner. */
const NAV: { title: string; items: { href: string; label: string; adminOnly?: boolean }[] }[] = [
  { title: "Company", items: [
    { href: "/admin", label: "Overview" },
    { href: "/admin/metrics", label: "Company metrics" },
  ] },
  { title: "Find and build", items: [
    { href: "/admin/discovery", label: "Discovery" },
    { href: "/admin/businesses", label: "Businesses" },
    { href: "/admin/websites", label: "Websites" },
    { href: "/admin/jobs", label: "Factory jobs" },
  ] },
  { title: "Reach owners", items: [
    { href: "/admin/claims", label: "Claims" },
    { href: "/admin/pipeline", label: "Pipeline" },
    { href: "/admin/outreach", label: "Email campaigns" },
    { href: "/admin/suppressions", label: "Do-not-contact" },
    { href: "/admin/contact-rules", label: "Contact rules" },
  ] },
  { title: "Library", items: [
    { href: "/admin/templates", label: "Templates" },
    { href: "/admin/photos", label: "Photo library" },
    { href: "/admin/taxonomy", label: "Business types" },
  ] },
  { title: "Team", items: [
    { href: "/admin/activity", label: "Activity log" },
    { href: "/admin/users", label: "Users", adminOnly: true },
    { href: "/admin/settings", label: "Settings", adminOnly: true },
  ] },
];

const staffSignOut = () => logout("/admin/login");

function Shell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const user = useUser();
  const [open, setOpen] = useState(false); // the menu on phones; wider screens always show it
  const button = useRef<HTMLButtonElement>(null);
  useEffect(() => setOpen(false), [pathname]);
  useEffect(() => {
    if (!open) return;
    const close = (e: KeyboardEvent) => { if (e.key === "Escape") { setOpen(false); button.current?.focus(); } };
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, [open]);
  const groups = NAV.map((g) => ({ ...g, items: g.items.filter((item) => !item.adminOnly || user.role === "admin") }));
  const isActive = (href: string) => (href === "/admin" ? pathname === "/admin" : pathname.startsWith(href));
  return (
    <div className="gw-staff min-h-dvh md:grid md:grid-cols-[256px_minmax(0,1fr)]">
      {/* On desktop the menu scrolls on its own above the account block, so the last items are never covered. */}
      <aside className="gw-rail bg-night text-white max-md:sticky max-md:top-0 max-md:z-30 md:sticky md:top-3 md:ml-3 md:flex md:h-[calc(100dvh-1.5rem)] md:flex-col md:overflow-hidden md:rounded-2xl">
        <div className="flex items-center justify-between px-5 py-4 max-md:py-2 md:block md:pt-5">
          <Logo href="/admin" on="dark" />
          <button ref={button} type="button" aria-expanded={open} aria-controls="staff-menu" onClick={() => setOpen(!open)}
            className="gw-press -mr-3 inline-flex min-h-11 items-center gap-2 rounded-md px-3 font-semibold md:hidden">
            <Icon name={open ? "close" : "menu"} />
            <span className="sr-only">Menu, now on </span>{groups.flatMap((g) => g.items).find((item) => isActive(item.href))?.label ?? "Menu"}
          </button>
        </div>
        <div id="staff-menu" className={cx("max-md:absolute max-md:inset-x-0 max-md:top-full max-md:max-h-[calc(100dvh-3.75rem)] max-md:overflow-y-auto max-md:border-t max-md:border-white/15 max-md:bg-night md:contents", !open && "max-md:hidden")}>
          <nav aria-label="Staff" className="grid gap-4 px-3 py-3 md:gap-2.5 md:py-2 [scrollbar-color:var(--color-ube-200)_transparent] [scrollbar-width:thin] md:min-h-0 md:flex-1 md:content-start md:overflow-y-auto md:pt-1">
            {groups.map((g, i) => (
              <div key={g.title} role="group" aria-labelledby={`staff-group-${i}`}>
                <p id={`staff-group-${i}`} className="px-3 pb-1 text-[0.8125rem] text-ube-200">{g.title}</p>
                <div className="grid gap-0.5 max-md:grid-cols-2 max-md:gap-1">
                  {g.items.map((item) => {
                    const active = isActive(item.href);
                    return (
                      <Link key={item.href} href={item.href} onClick={() => setOpen(false)} aria-current={active ? "page" : undefined} className={cx(
                        "whitespace-nowrap rounded-md px-3 py-1 text-[0.9375rem] font-medium max-md:flex max-md:min-h-11 max-md:items-center",
                        active ? "bg-white text-ube-900" : "text-ube-100 hover:bg-white/10 hover:text-white",
                      )}>
                        {item.label}
                      </Link>
                    );
                  })}
                </div>
              </div>
            ))}
          </nav>
          <div className="shrink-0 border-t border-white/15 px-6 py-3 text-sm text-ube-100">
            <div className="truncate">{user.email}</div>
            <div className="mt-1 flex items-center justify-between">
              <Badge tone="gray">{user.role}</Badge>
              <button onClick={staffSignOut} className="-mr-2 inline-flex min-h-8 items-center rounded-md px-2 font-semibold underline-offset-4 hover:underline max-md:min-h-11">Sign out</button>
            </div>
          </div>
        </div>
      </aside>
      {open && <button type="button" aria-label="Close the menu" tabIndex={-1} onClick={() => setOpen(false)} className="gw-fade fixed inset-0 z-20 bg-ube-950/50 md:hidden" />}
      <main className="min-w-0 px-4 pb-12 pt-6 sm:px-6 md:pt-3">{children}</main>
    </div>
  );
}

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  // The staff sign-in page lives here but must open for someone who is signed out.
  if (usePathname() === "/admin/login") return <>{children}</>;
  return (
    <AuthGuard roles={["admin", "operator", "readonly"]} signIn="/admin/login">
      <Shell>{children}</Shell>
    </AuthGuard>
  );
}

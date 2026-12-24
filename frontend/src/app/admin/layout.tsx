"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { AuthGuard, useUser } from "@/components/auth-guard";
import { Logo } from "@/components/logo";
import { Badge, Button, cx } from "@/components/ui";
import { logout } from "@/lib/api";

const NAV = [
  { href: "/admin", label: "Overview" },
  { href: "/admin/metrics", label: "Company metrics" },
  { href: "/admin/discovery", label: "Discovery" },
  { href: "/admin/businesses", label: "Businesses" },
  { href: "/admin/websites", label: "Websites" },
  { href: "/admin/jobs", label: "Factory jobs" },
  { href: "/admin/claims", label: "Claims" },
  { href: "/admin/pipeline", label: "Pipeline" },
  { href: "/admin/outreach", label: "Email campaigns" },
  { href: "/admin/suppressions", label: "Do-not-contact" },
  { href: "/admin/contact-rules", label: "Contact rules" },
  { href: "/admin/templates", label: "Templates" },
  { href: "/admin/photos", label: "Photo library" },
  { href: "/admin/taxonomy", label: "Business types" },
  { href: "/admin/activity", label: "Activity log" },
  { href: "/admin/users", label: "Users", adminOnly: true },
  { href: "/admin/settings", label: "Settings", adminOnly: true },
];

const staffSignOut = () => logout("/admin/login");

function Shell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const user = useUser();
  return (
    <div className="min-h-dvh md:grid md:grid-cols-[220px_1fr]">
      {/* On desktop the menu scrolls on its own above the account block, so the last items are never covered. */}
      <aside className="border-b border-line bg-white md:sticky md:top-0 md:flex md:h-dvh md:flex-col md:border-b-0 md:border-r">
        <div className="flex items-center justify-between px-5 py-4 md:block">
          <Logo href="/admin" />
          <Button size="sm" variant="ghost" onClick={staffSignOut} className="md:hidden">Sign out</Button>
        </div>
        <nav aria-label="Staff" className="flex gap-1 overflow-x-auto px-3 pb-3 [scrollbar-width:none] max-md:pr-12 max-md:[mask-image:linear-gradient(to_right,black_85%,transparent)] md:min-h-0 md:flex-1 md:flex-col md:overflow-x-hidden md:overflow-y-auto md:pb-3">
          {NAV.filter((item) => !("adminOnly" in item) || user.role === "admin").map((item) => {
            const active = item.href === "/admin" ? pathname === "/admin" : pathname.startsWith(item.href);
            return (
              <Link key={item.href} href={item.href} aria-current={active ? "page" : undefined} className={cx(
                "whitespace-nowrap rounded-lg px-3 py-2 text-sm font-medium",
                active ? "bg-brand-50 text-brand-900" : "text-stone-600 hover:bg-stone-100 hover:text-ink",
              )}>
                {item.label}
              </Link>
            );
          })}
        </nav>
        <div className="hidden shrink-0 border-t border-line p-4 text-xs md:block">
          <div className="truncate font-medium">{user.email}</div>
          <div className="mt-1 flex items-center justify-between">
            <Badge tone="gray">{user.role}</Badge>
            <button onClick={staffSignOut} className="-mr-2 inline-flex min-h-8 items-center rounded-md px-2 text-stone-600 hover:bg-stone-100 hover:text-ink">Sign out</button>
          </div>
        </div>
      </aside>
      <main className="min-w-0 px-5 py-8 md:px-8">{children}</main>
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

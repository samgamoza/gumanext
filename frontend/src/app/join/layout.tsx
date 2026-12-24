import type { Metadata } from "next";

export const metadata: Metadata = { title: "Set up your login", robots: { index: false }, referrer: "no-referrer" };

export default function JoinLayout({ children }: { children: React.ReactNode }) {
  return children;
}

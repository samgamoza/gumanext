import type { Metadata } from "next";

export const metadata: Metadata = { title: "Automatic messages", robots: { index: false }, referrer: "no-referrer" };

export default function MessagesLayout({ children }: { children: React.ReactNode }) {
  return children;
}

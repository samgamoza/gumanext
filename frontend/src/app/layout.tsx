import type { Metadata } from "next";
import "./globals.css";
import { BRAND, TAGLINE } from "@/lib/brand";

export const metadata: Metadata = {
  title: { default: `${BRAND}: ${TAGLINE}`, template: `%s · ${BRAND}` },
  description: `${TAGLINE}. We already built your business a website: claim it free.`,
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-dvh font-sans">{children}</body>
    </html>
  );
}

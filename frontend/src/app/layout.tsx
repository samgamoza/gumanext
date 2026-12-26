import type { Metadata } from "next";
import { Mona_Sans, Unbounded } from "next/font/google";
import "./globals.css";
import { BRAND, TAGLINE } from "@/lib/brand";

const mona = Mona_Sans({ subsets: ["latin"], variable: "--font-mona", display: "swap" });
// Headings only: wide, round letters, drawn like the gateway's arches.
const unbounded = Unbounded({ subsets: ["latin"], variable: "--font-unbounded", display: "swap" });

export const metadata: Metadata = {
  title: { default: `${BRAND}: ${TAGLINE}`, template: `%s · ${BRAND}` },
  description: "Free websites for small businesses. We build yours from your public listing, you check it, and it goes online only when you claim it.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${mona.variable} ${unbounded.variable}`}>
      <body className="min-h-dvh font-sans">{children}</body>
    </html>
  );
}

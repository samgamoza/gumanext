import type { Metadata } from "next";

export const metadata: Metadata = { title: "Choose a new password", robots: { index: false }, referrer: "no-referrer" };

export default function ResetPasswordLayout({ children }: { children: React.ReactNode }) {
  return children;
}

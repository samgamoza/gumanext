import type { Metadata } from "next";

export const metadata: Metadata = { title: "Claim your website" };

export default function ClaimSubdomainLayout({ children }: { children: React.ReactNode }) {
  return children;
}

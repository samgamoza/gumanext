import type { Metadata } from "next";

export const metadata: Metadata = { title: "Your private website" };

export default function StartTokenLayout({ children }: { children: React.ReactNode }) {
  return children;
}

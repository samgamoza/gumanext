import type { Metadata } from "next";

export const metadata: Metadata = { title: "Get your free website" };

export default function GetStartedLayout({ children }: { children: React.ReactNode }) {
  return children;
}

import type { Metadata } from "next";

// The staff entrance is not something to find through a search engine.
export const metadata: Metadata = {
  title: "Staff sign-in",
  robots: { index: false, follow: false },
};

export default function StaffSignInLayout({ children }: { children: React.ReactNode }) {
  return children;
}

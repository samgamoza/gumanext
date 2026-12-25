import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // The end-to-end tests (playwright.config.ts) build into their own folder, beside a running dev server, and
  // serve it with `next start`, which does not serve a standalone build.
  output: process.env.NEXT_DIST_DIR ? undefined : "standalone",
  distDir: process.env.NEXT_DIST_DIR ?? ".next",
  poweredByHeader: false,
  devIndicators: false, // it sits on the phone tab bar and on Sign out
  // Staging on Vercel (docs/STAGING_VERCEL.md): a project with several services has no /_next/image there.
  images: { unoptimized: Boolean(process.env.VERCEL) },
  reactStrictMode: true,
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Frame-Options", value: "DENY" },
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
        ],
      },
    ];
  },
};

export default nextConfig;

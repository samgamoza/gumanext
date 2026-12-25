import type { ReactNode } from "react";
import { BrandLogo } from "@/components/logo";
import { Gateway } from "@/components/scenes";

/** Every way into an owner's account: the gateway, live, and a white sheet beside it (on a phone, rising into it). */
export function SignInShell({ children }: { children: ReactNode }) {
  return (
    <div className="theme-gn gateway relative isolate flex min-h-dvh flex-col lg:p-4">
      <div aria-hidden="true" className="absolute inset-0 -z-10 overflow-hidden"><Gateway /></div>
      <main className="gw-sheet mt-[max(9rem,24svh)] flex-1 rounded-t-[1.75rem] bg-white px-5 pb-10 pt-8 sm:px-10 lg:mt-0 lg:flex lg:w-[34rem] lg:flex-col lg:justify-center lg:rounded-[1.75rem] lg:px-16">
        <div className="mx-auto w-full max-w-sm">
          <BrandLogo />
          {children}
        </div>
      </main>
    </div>
  );
}

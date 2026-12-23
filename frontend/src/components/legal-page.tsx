import type { ReactNode } from "react";
import { display } from "@/components/landing-font";
import { BrandLogo } from "@/components/logo";
import { LEGAL_ADDRESS, LEGAL_CONTACT, LEGAL_NAME, LEGAL_REVIEWED_ON } from "@/lib/legal";

/** The privacy notice and the terms: one readable column in the light theme of the claim pages. */
export function LegalPage({ title, intro, children }: { title: string; intro: ReactNode; children: ReactNode }) {
  return (
    <div className={`${display.variable} theme-gn theme-claim mx-auto max-w-2xl px-5 pb-20 pt-6`}>
      <BrandLogo />
      <main className="mt-8">
        <h1 className="text-balance font-display text-4xl font-bold tracking-[-0.02em]">{title}</h1>
        {LEGAL_REVIEWED_ON ? <p className="mt-2 text-stone-600">In effect from {LEGAL_REVIEWED_ON}</p> : (
          <p role="note" className="mt-4 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-base leading-relaxed text-amber-900">
            <strong className="font-semibold">This is a draft.</strong> A lawyer has not approved it yet, so it may change.
          </p>
        )}
        <div className="mt-5 text-lg leading-relaxed text-stone-700">{intro}</div>
        <div className="mt-10 grid gap-9">{children}</div>
        <LegalSection title="How to reach us">
          <p>
            {LEGAL_NAME}{LEGAL_ADDRESS && <>, {LEGAL_ADDRESS}</>}.{" "}
            {LEGAL_CONTACT ? <>Write to or call <strong className="font-semibold">{LEGAL_CONTACT}</strong>.</>
              : "Reply to any text or email we sent you, or ask for a person in the chat on your private page."}
          </p>
        </LegalSection>
      </main>
    </div>
  );
}

export function LegalSection({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="text-base leading-relaxed text-stone-700 last:mt-9 [&_li]:pl-1 [&_p+p]:mt-3 [&_ul]:mt-3 [&_ul]:grid [&_ul]:list-disc [&_ul]:gap-2 [&_ul]:pl-5">
      <h2 className="mb-2 font-display text-xl font-bold tracking-[-0.01em] text-ink">{title}</h2>
      {children}
    </section>
  );
}

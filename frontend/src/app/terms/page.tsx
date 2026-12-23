import type { Metadata } from "next";
import Link from "next/link";
import { LegalPage, LegalSection } from "@/components/legal-page";
import { BRAND, SITE_DOMAIN } from "@/lib/brand";
import { LEGAL_REVIEWED_ON } from "@/lib/legal";

export const metadata: Metadata = { title: "Terms", ...(!LEGAL_REVIEWED_ON && { robots: { index: false } }) };

export default function TermsPage() {
  return (
    <LegalPage title="Terms" intro={<p>What you can expect from {BRAND}, and what we ask of you, when you claim and use a website.</p>}>
      <LegalSection title="Claiming a website">
        <p>Claim a website only for a business you own or are allowed to act for. We check claims, and we can refuse or undo one that turns out to be wrong.</p>
        <p>Nothing goes online until a claim is confirmed. You don&apos;t have to claim anything.</p>
      </LegalSection>
      <LegalSection title="What is free and what is not">
        <p>Claiming is free. The Free plan has no monthly charge and includes a website on a {SITE_DOMAIN} address. Extras such as your own domain are on paid plans. You see the price before you choose one, and you are never moved to a paid plan without asking for it.</p>
      </LegalSection>
      <LegalSection title="Your content">
        <p>What you add stays yours. You let us store it and show it on your website. You are responsible for it being true, lawful and yours to use, and for answering your own customers.</p>
        <p>We write the first version from public information, so please check it. Correct anything that is wrong.</p>
      </LegalSection>
      <LegalSection title="The AI assistant">
        <p>If your website has an assistant, it answers from the details you give it. It can still be wrong. Check what it knows, and switch it off any time.</p>
      </LegalSection>
      <LegalSection title="What isn&apos;t allowed">
        <p>Don&apos;t use a website to deceive people, break the law, or harm others or the service. We can take down a website that does.</p>
      </LegalSection>
      <LegalSection title="Keeping it running">
        <p>We work to keep websites online, but we can&apos;t promise they will never be interrupted. If we change these terms in a way that matters to you, we will tell you first.</p>
        <p>See also how we handle <Link prefetch={false} href="/privacy" className="py-3 font-medium text-brand-700 underline underline-offset-2">your information</Link>.</p>
      </LegalSection>
    </LegalPage>
  );
}

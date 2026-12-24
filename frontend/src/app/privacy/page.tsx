import type { Metadata } from "next";
import Link from "next/link";
import { LegalPage, LegalSection } from "@/components/legal-page";
import { BRAND } from "@/lib/brand";
import { LEGAL_REVIEWED_ON } from "@/lib/legal";

export const metadata: Metadata = { title: "Privacy", ...(!LEGAL_REVIEWED_ON && { robots: { index: false } }) };

// Every statement here describes what the product does. If that changes, change this too (docs/LEGAL_PAGES.md).
export default function PrivacyPage() {
  return (
    <LegalPage title="Privacy" intro={
      <p>What {BRAND} knows about you and your business, where it came from, and how to have it corrected or removed.</p>
    }>
      <LegalSection title="If you own a business we made a website for">
        <p>We collect what is already public about local businesses: the name, type of business, address, phone number, email, Facebook page and website. It comes from public listings and directories.</p>
        <p>We use it to make a private draft website and to tell you about it. Only people with the private link can see the draft. It goes online only if someone claims it.</p>
      </LegalSection>
      <LegalSection title="If you claim or ask for a website">
        <ul>
          <li>Your name, and the mobile number or email you use to confirm it&apos;s you.</li>
          <li>Your password, stored in a form nobody can read back, including us.</li>
          <li>The internet address and browser used for the claim. This helps us stop people claiming a business that isn&apos;t theirs.</li>
          <li>A business registration number, only if you choose that way to confirm.</li>
          <li>What you write to our assistant. It is an AI, and our team can read the conversation.</li>
        </ul>
        <p>If you pay for a plan, our payment company handles your card or e-wallet. We see that you paid, not your card number.</p>
      </LegalSection>
      <LegalSection title="If you visit a website we host">
        <p>We count visits without storing your internet address. If you fill in a form, book, or chat on a business&apos;s website, that business, and any staff it gives a login to, sees what you sent, and we store it for them. An AI may answer the chat.</p>
      </LegalSection>
      <LegalSection title="Who else sees it">
        <p>We don&apos;t sell personal information. We share only what is needed with the companies that deliver our texts and emails, process payments and host our servers, and with the authorities when the law requires it.</p>
      </LegalSection>
      <LegalSection title="In your browser">
        <p>We keep you signed in, and remember a claim you have started, using your browser&apos;s own storage. We don&apos;t use advertising trackers.</p>
      </LegalSection>
      <LegalSection title="How long we keep it">
        <p>We keep it while your website or account exists, and while we need it to answer for a claim or a payment. You can ask us to delete it sooner.</p>
      </LegalSection>
      <LegalSection title="Your rights">
        <p>Under the Philippine Data Privacy Act of 2012 you can ask to see the personal information we hold about you, correct it, have it removed or blocked, get a copy, or object to how we use it. You can also complain to the National Privacy Commission.</p>
        <ul>
          <li>To stop our messages, reply STOP to a text or use the unsubscribe link in an email.</li>
          <li>To stop automatic messages from a business that uses us, open the link at the end of its email.</li>
          <li>To take down a website that is online but unclaimed, open its claim page and choose &ldquo;Not your business, or want it taken down?&rdquo;</li>
        </ul>
        <p>See also our <Link prefetch={false} href="/terms" className="py-3 font-medium text-brand-700 underline underline-offset-2">terms</Link>.</p>
      </LegalSection>
    </LegalPage>
  );
}

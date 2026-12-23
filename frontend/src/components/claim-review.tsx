import type { ReactNode } from "react";
import { StepHeading } from "@/components/step-heading";
import { CLAIM_REVIEW_TIME, SUPPORT_CONTACT } from "@/lib/brand";

/**
 * What an owner reads while our team checks their claim: what happens next, how they will hear, and what they can do
 * meanwhile. The time it takes and a direct contact appear only once we have real ones to give (lib/brand.ts).
 */
export function ClaimInReview({ heading = "h2", focus, message, willPublish, children }: {
  heading?: "h1" | "h2";
  /** This replaced the step before it (see StepHeading). */
  focus?: boolean;
  message: string;
  /** The site is a private draft, so approval is also what puts it online. */
  willPublish: boolean;
  children?: ReactNode;
}) {
  return (
    <div className="grid gap-3">
      <StepHeading as={heading} focus={focus} title="We're checking your claim">Thank you. We&apos;re checking your claim.</StepHeading>
      <p className="text-base leading-relaxed text-stone-700">{message}</p>
      <ul className="grid list-disc gap-1.5 pl-5 text-base leading-relaxed text-stone-700 marker:text-stone-400">
        {CLAIM_REVIEW_TIME && <li>This usually takes {CLAIM_REVIEW_TIME}.</li>}
        {willPublish && <li>Your website stays private until then, and goes online when the claim is approved.</li>}
        {willPublish && <li>Your private link still works, so you can look at the website in the meantime.</li>}
        <li>You don&apos;t need to do anything else for now.</li>
        {SUPPORT_CONTACT && <li>Questions? Reach us at <strong className="font-semibold">{SUPPORT_CONTACT}</strong>.</li>}
      </ul>
      {children}
    </div>
  );
}

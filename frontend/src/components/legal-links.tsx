import Link from "next/link";
import { LEGAL_REVIEWED_ON } from "@/lib/legal";

const link = "py-3 font-medium text-brand-700 underline underline-offset-2";

/** Under a form that takes an owner's details. It asks for agreement only once there is approved text to agree to. */
export function LegalLinks() {
  const terms = <Link prefetch={false} href="/terms" target="_blank" className={link}>terms</Link>;
  const privacy = <Link prefetch={false} href="/privacy" target="_blank" className={link}>privacy notice</Link>;
  return (
    <p className="text-sm leading-relaxed text-stone-600">
      {LEGAL_REVIEWED_ON ? <>By continuing you agree to our {terms}. Read how we use your details in our {privacy}.</>
        : <>Read our {terms} and {privacy}.</>}
    </p>
  );
}

"use client";

import Link from "next/link";
import { useState } from "react";
import { Alert, Card } from "@/components/ui";
import { api, problemMessage } from "@/lib/api";
import type { PrivateLinkSent, PublicSiteInfo } from "@/lib/types";

const action = "gw-press inline-flex min-h-12 w-full items-center justify-center rounded-xl bg-mango-400 px-5 text-base font-semibold text-night-950 hover:bg-mango-300 disabled:opacity-60";

// The padding is hit area only: it makes a link inside a sentence tall enough for a thumb without moving the text.
const inlineLink = "py-3 font-medium text-brand-700 underline underline-offset-2";

/**
 * What an owner sees when "Find my website" finds a website nobody has claimed yet.
 *
 * Such a website is private: it has no public address and is not shown here. The page offers one thing, to
 * send its private link to the number or email on record for the business. The visitor never types where it
 * goes, so only the owner can open what arrives.
 */
export function PrivateLink({ site }: { site: PublicSiteInfo }) {
  const [sent, setSent] = useState<PrivateLinkSent | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const bySms = site.link_channel === "sms";
  const where = bySms
    ? `the mobile number ending ${site.masked_phone?.slice(-4)}`
    : site.masked_email;

  async function send() {
    setBusy(true);
    setError("");
    try {
      setSent(await api<PrivateLinkSent>(`/public/sites/${site.subdomain}/private-link`, { method: "POST", auth: false, timeoutMs: 15_000 }));
    } catch (err) {
      setError(problemMessage(err));
    } finally {
      setBusy(false);
    }
  }

  if (!site.link_channel) {
    return (
      <Card className="gw-enter">
        <h2 className="font-display text-2xl font-bold tracking-[-0.015em]">We can&apos;t send you this website&apos;s link</h2>
        <p className="mt-3 text-base leading-relaxed text-stone-700">
          This website is private, and we open it only from a link sent to the business&apos;s own number or email.
          We have none on record that we may use.
        </p>
        <p className="mt-4 text-base">
          <Link href="/get-started" className="inline-flex min-h-11 items-center font-medium text-brand-700 underline underline-offset-2">
            Tell us about your business and we&apos;ll send you a link
          </Link>
        </p>
      </Card>
    );
  }

  if (sent) return <LinkSent sent={sent} heading="h2" />;

  return (
    <Card className="gw-enter">
      <h2 className="font-display text-2xl font-bold tracking-[-0.015em]">Your website is ready, and still private</h2>
      <p className="mt-3 text-base leading-relaxed text-stone-700">
        Nobody can see it yet. To keep it that way, we open it only from a private link, which we&apos;ll send
        to {bySms ? where : <strong className="font-semibold [overflow-wrap:anywhere]">{where}</strong>}.
      </p>
      <div className="mt-5 grid gap-3">
        {error && <Alert>{error}</Alert>}
        <button type="button" className={action} onClick={send} disabled={busy} aria-busy={busy}>
          {busy ? "Sending…" : bySms ? "Text me my private link" : "Email me my private link"}
        </button>
        <p className="text-sm leading-relaxed text-stone-600">
          Free, and nothing goes online until you say so.{" "}
          {bySms ? "Not your number? " : "Not your email? "}
          <Link href="/get-started" className={inlineLink}>Tell us about your business</Link>.
        </p>
      </div>
    </Card>
  );
}

function LinkSent({ sent, heading: Heading }: { sent: PrivateLinkSent; heading: "h1" | "h2" }) {
  return (
    <Card className="gw-enter">
      <div role="status">
        <Heading className="font-display text-2xl font-bold tracking-[-0.015em]">{sent.channel === "sms" ? "Check your texts" : "Check your email"}</Heading>
        <p className="mt-3 text-base leading-relaxed text-stone-700">
          We sent the private link to {sent.channel === "sms" ? `the number ending ${sent.sent_to.slice(-4)}` : <strong className="font-semibold [overflow-wrap:anywhere]">{sent.sent_to}</strong>}.
          Open it to see your website and claim it. It can take a minute to arrive.
        </p>
      </div>
      <p className="mt-4 text-sm leading-relaxed text-stone-600">
        {sent.channel === "sms" ? "Not your number any more? " : "Not your email any more? "}
        <Link href="/get-started" className={inlineLink}>Tell us about your business</Link> and we&apos;ll send a link to you.
      </p>
    </Card>
  );
}

/** The private link has expired: one tap sends a new one to the contact on record. */
export function ExpiredLink({ token }: { token: string }) {
  const [sent, setSent] = useState<PrivateLinkSent | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function send() {
    setBusy(true);
    setError("");
    try {
      setSent(await api<PrivateLinkSent>(`/public/start/${token}/new-link`, { method: "POST", auth: false, timeoutMs: 15_000 }));
    } catch (err) {
      setError(problemMessage(err));
    } finally {
      setBusy(false);
    }
  }

  if (sent) return <LinkSent sent={sent} heading="h1" />;
  return (
    <Card>
      <h1 className="font-display text-2xl font-bold tracking-[-0.015em]">This link has expired</h1>
      <p className="mt-3 text-base leading-relaxed text-stone-700">
        Private links work for a few weeks. Your website is still saved and still private. We can send a new link to the
        number or email we have for the business.
      </p>
      <div className="mt-5 grid gap-3">
        {error && <Alert>{error}</Alert>}
        <button type="button" className={action} onClick={send} disabled={busy} aria-busy={busy}>
          {busy ? "Sending…" : "Send me a new link"}
        </button>
        <p className="text-sm leading-relaxed text-stone-600">
          Changed your number or email? <Link href="/get-started" className={inlineLink}>Tell us about your business</Link>.
        </p>
      </div>
    </Card>
  );
}

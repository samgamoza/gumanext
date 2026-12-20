"use client";

import { useState } from "react";
import { Alert } from "@/components/ui";
import { api, problemMessage } from "@/lib/api";
import { BRAND, SITE_DOMAIN } from "@/lib/brand";

/**
 * Owner-facing reassurance for the claim pages. Most owners never asked for a website, so before we ask them
 * for anything we answer their three questions in plain sight: is it free, who can see it, and what happens if
 * they ignore it. Every statement here must stay true to how the platform behaves.
 */
export function WhyThisSite({ expiresAt, published = false, subdomain }: { expiresAt?: string; published?: boolean; subdomain?: string }) {
  const expires = expiresAt
    ? new Date(expiresAt).toLocaleDateString(undefined, { day: "numeric", month: "long", year: "numeric" })
    : null;

  const points: [string, string][] = published
    ? [
        ["Free to claim.", "Your own domain and other extras are optional, and you can add them later."],
        ["Made from public listings.", "We put this site together from public business listings and directories."],
        ["Yours to change or remove.", "Claim it to edit anything. If you don't want it online, ask us to take it down."],
      ]
    : [
        ["Free to claim.", "Your own domain and other extras are optional, and you can add them later."],
        ["Private until you say so.", "Only people with this link can see it. Nothing goes online unless you claim it."],
        ["Fine to ignore.", `You don't need to do anything.${expires ? ` This link stops working on ${expires}.` : ""}`],
      ];

  return (
    <section aria-label="What you should know" className="rounded-xl border border-brand-100 bg-brand-50 px-4 py-4 text-brand-900">
      <ul className="grid gap-2.5 text-sm leading-relaxed">
        {points.map(([lead, rest]) => (
          <li key={lead} className="flex gap-2.5">
            <svg viewBox="0 0 16 16" aria-hidden="true" className="mt-1 size-4 shrink-0 text-brand-600">
              <path d="M3 8.5l3.2 3L13 4.5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
            <span><strong className="font-semibold">{lead}</strong> {rest}</span>
          </li>
        ))}
      </ul>
      <details className="group mt-3 border-t border-brand-100 pt-3 text-sm [&_summary::-webkit-details-marker]:hidden">
        <summary className="flex min-h-11 cursor-pointer list-none items-center justify-between gap-3 font-medium">
          <span>Who is {BRAND}, and why me?</span>
          <svg viewBox="0 0 16 16" aria-hidden="true" className="size-4 shrink-0 transition-transform duration-200 ease-(--ease-out-expo) group-open:rotate-180">
            <path d="M4 6l4 4 4-4" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </summary>
        <div className="grid gap-2.5 pb-1 leading-relaxed">
          <p>
            {BRAND} makes websites for local businesses that customers can&apos;t find online yet. We put this one
            together from public business listings and directories. {BRAND} websites live on {SITE_DOMAIN} addresses.
          </p>
          <p>
            To stop hearing from us, reply STOP to any text we sent you, or use the unsubscribe link at the bottom of
            any email from us.
          </p>
        </div>
      </details>
      {published && subdomain && <RemovalRequest subdomain={subdomain} />}
    </section>
  );
}

/** "Not my business, or I want it taken down": leaving is as easy as claiming. A person on our team handles it. */
function RemovalRequest({ subdomain }: { subdomain: string }) {
  const [form, setForm] = useState({ name: "", contact: "", reason: "" });
  const [state, setState] = useState<"idle" | "busy" | "sent">("idle");
  const [error, setError] = useState("");
  const input = "h-12 w-full rounded-xl border border-stone-400 bg-white px-3.5 text-base text-ink";

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setState("busy"); setError("");
    try {
      await api(`/public/sites/${subdomain}/removal-request`, {
        auth: false, timeoutMs: 15_000,
        body: { name: form.name.trim(), contact: form.contact.trim(), reason: form.reason.trim() || null },
      });
      setState("sent");
    } catch (err) {
      setError(problemMessage(err));
      setState("idle");
    }
  }

  return (
    <details className="group mt-1 border-t border-brand-100 pt-3 text-sm [&_summary::-webkit-details-marker]:hidden">
      <summary className="flex min-h-11 cursor-pointer list-none items-center justify-between gap-3 font-medium">
        <span>Not your business, or want it taken down?</span>
        <svg viewBox="0 0 16 16" aria-hidden="true" className="size-4 shrink-0 transition-transform duration-200 ease-(--ease-out-expo) group-open:rotate-180">
          <path d="M4 6l4 4 4-4" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </summary>
      {state === "sent" ? (
        <Alert tone="green">Thank you. A person on our team will take this website down and may contact you to confirm.</Alert>
      ) : (
        <form onSubmit={submit} className="grid gap-3 pb-1">
          <p className="leading-relaxed">Tell us how to reach you and we will take it down. You don&apos;t need an account.</p>
          <label className="grid gap-1.5 font-medium">Your name
            <input className={input} required minLength={2} autoComplete="name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
          </label>
          <label className="grid gap-1.5 font-medium">Mobile number or email
            <input className={input} required minLength={5} value={form.contact} onChange={(e) => setForm({ ...form, contact: e.target.value })} />
          </label>
          <label className="grid gap-1.5 font-medium">Anything we should know <span className="font-normal text-stone-600">Optional</span>
            <input className={input} maxLength={1000} value={form.reason} onChange={(e) => setForm({ ...form, reason: e.target.value })} />
          </label>
          {error && <Alert>{error}</Alert>}
          <button type="submit" disabled={state === "busy"} aria-busy={state === "busy"}
            className="gw-press inline-flex min-h-12 items-center justify-center rounded-xl border border-brand-600 bg-white px-5 text-base font-semibold text-brand-700 hover:bg-brand-50 disabled:opacity-60">
            {state === "busy" ? "Sending your request…" : "Ask to take it down"}
          </button>
        </form>
      )}
    </details>
  );
}

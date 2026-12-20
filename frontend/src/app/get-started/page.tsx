"use client";

import Link from "next/link";
import { useState } from "react";
import { display } from "@/components/landing-font";
import { BrandLogo } from "@/components/logo";
import { cx } from "@/components/ui";
import { ApiError, api, problemMessage } from "@/lib/api";

// Mirrors REQUESTABLE_INDUSTRIES in backend/app/schemas/site_request.py, worded the way owners describe themselves.
const TRADES: [string, string][] = [
  ["restaurant", "Restaurant, carinderia or café"],
  ["beauty", "Salon, spa or barbershop"],
  ["auto_repair", "Auto repair shop"],
  ["dental", "Dental clinic"],
  ["medical_clinic", "Medical clinic"],
  ["retail", "Store or sari-sari store"],
  ["construction", "Construction or contractor"],
  ["plumbing", "Plumbing"],
  ["electrical", "Electrical services"],
  ["education", "School or tutorial center"],
  ["resort", "Resort, inn or pension house"],
  ["legal", "Law office"],
  ["accounting", "Accounting or bookkeeping"],
  ["general", "Something else"],
];

const field =
  "h-12 w-full rounded-xl border-2 border-cream-200 bg-white px-3.5 text-base text-cocoa-900 placeholder:text-cocoa-600 focus:border-brand-600 focus:outline-none";

function Label({ htmlFor, children, optional }: { htmlFor: string; children: React.ReactNode; optional?: boolean }) {
  return (
    <label htmlFor={htmlFor} className="mb-1.5 flex items-baseline justify-between gap-3 text-sm font-medium text-cocoa-900">
      <span>{children}</span>
      {optional && <span className="text-xs font-normal text-cocoa-600">Optional</span>}
    </label>
  );
}

interface Form {
  business_name: string; industry: string; city: string; province: string; services: string;
  owner_name: string; owner_email: string; owner_phone: string; website: string;
}

const EMPTY: Form = {
  business_name: "", industry: "", city: "", province: "", services: "",
  owner_name: "", owner_email: "", owner_phone: "", website: "",
};

function requestError(err: unknown): string {
  if (err instanceof ApiError && err.status === 429) {
    return "You've sent a few requests already. Please wait an hour and try again, or check your email for our link.";
  }
  if (err instanceof ApiError && err.status === 422) {
    return "Some details don't look right. Check them and try again.";
  }
  return problemMessage(err);
}

export default function GetStartedPage() {
  const [form, setForm] = useState<Form>(EMPTY);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [sentTo, setSentTo] = useState("");

  const set = (key: keyof Form) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
    setForm({ ...form, [key]: e.target.value });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true); setError("");
    try {
      await api("/public/site-requests", {
        auth: false, timeoutMs: 30_000,
        body: {
          business_name: form.business_name.trim(), industry: form.industry, city: form.city.trim(),
          province: form.province.trim() || null, owner_name: form.owner_name.trim(),
          owner_email: form.owner_email.trim(), owner_phone: form.owner_phone.trim() || null,
          services: form.services.split(",").map((s) => s.trim()).filter(Boolean).slice(0, 12),
          website: form.website || null,
        },
      });
      setSentTo(form.owner_email.trim());
      window.scrollTo({ top: 0 });
    } catch (err) {
      setError(requestError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className={cx(display.variable, "theme-gz min-h-dvh bg-cream-50 text-cocoa-900 selection:bg-mango-300")}>
      <header className="mx-auto flex max-w-6xl items-center justify-between px-5 py-4">
        <BrandLogo />
        <Link href="/login" className="-mr-3 inline-flex min-h-11 items-center rounded-lg px-3 text-sm font-medium text-cocoa-700 hover:bg-cream-100 hover:text-cocoa-900">
          Sign in
        </Link>
      </header>

      <main className="mx-auto grid max-w-6xl gap-10 px-5 pb-20 pt-6 md:pt-12 lg:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)] lg:gap-16">
        <div className="lg:pt-6">
          <h1 className="font-display text-[2.5rem] font-extrabold leading-[1] tracking-[-0.03em] text-balance sm:text-6xl">
            {sentTo ? "Check your email" : "Get your free website"}
          </h1>
          {!sentTo && (
            <>
              <p className="mt-5 max-w-md text-lg leading-relaxed text-cocoa-700">
                Didn&apos;t hear from us? Tell us about your business and we&apos;ll make its website, then email you a
                private link to it.
              </p>
              <ol className="mt-9 grid max-w-md gap-5">
                {[
                  ["Tell us about your business", "Its name, what you do and where you are."],
                  ["We build your website", "With your services, your town and a call button."],
                  ["You get a private link", "Look it over, fix anything, and claim it for free. Nothing goes live until you do."],
                ].map(([title, body], i) => (
                  <li key={title} className="grid grid-cols-[2.25rem_1fr] gap-3">
                    <span aria-hidden="true" className="grid size-9 place-items-center rounded-full bg-mango-400 font-display text-base font-bold">
                      {i + 1}
                    </span>
                    <span>
                      <span className="block font-semibold">{title}</span>
                      <span className="block text-base leading-relaxed text-cocoa-700">{body}</span>
                    </span>
                  </li>
                ))}
              </ol>
            </>
          )}
        </div>

        {sentTo ? (
          <div role="status" className="self-start rounded-2xl bg-white p-6 ring-1 ring-cream-200 sm:p-8">
            <p className="text-lg leading-relaxed">
              We&apos;re building your website now and will send a private link to{" "}
              <strong className="font-semibold [overflow-wrap:anywhere]">{sentTo}</strong> within a few minutes.
            </p>
            <ul className="mt-5 grid gap-2.5 text-base leading-relaxed text-cocoa-700">
              <li>Open the link to see your website, fix anything we got wrong, and claim it.</li>
              <li>Claiming is free. Your website goes live when you claim it.</li>
              <li>Nothing in your inbox? Look in your spam or promotions folder.</li>
            </ul>
            <div className="mt-7 flex flex-wrap gap-3">
              <Link href="/" className="inline-flex h-12 items-center rounded-xl bg-brand-600 px-5 text-base font-semibold text-white hover:bg-brand-700">
                Back to the home page
              </Link>
              <button
                type="button"
                onClick={() => { setSentTo(""); setForm({ ...EMPTY, owner_name: form.owner_name, owner_email: form.owner_email, owner_phone: form.owner_phone }); }}
                className="inline-flex h-12 items-center rounded-xl px-4 text-base font-medium text-cocoa-700 ring-1 ring-cream-200 hover:bg-cream-100"
              >
                Add another business
              </button>
            </div>
          </div>
        ) : (
          <form onSubmit={submit} className="grid gap-6 self-start rounded-2xl bg-white p-6 ring-1 ring-cream-200 sm:p-8">
            <fieldset className="grid gap-4 border-0 p-0">
              <legend className="mb-1 font-display text-xl font-bold tracking-[-0.01em]">Your business</legend>
              <div>
                <Label htmlFor="business_name">Business name</Label>
                <input id="business_name" required minLength={2} maxLength={255} autoComplete="organization"
                  value={form.business_name} onChange={set("business_name")} className={field} />
              </div>
              <div>
                <Label htmlFor="industry">Type of business</Label>
                <select id="industry" required value={form.industry} onChange={set("industry")}
                  className={cx(field, "pr-10", !form.industry && "text-cocoa-600")}>
                  <option value="" disabled>Choose one</option>
                  {TRADES.map(([value, label]) => <option key={value} value={value} className="text-cocoa-900">{label}</option>)}
                </select>
              </div>
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <Label htmlFor="city">Town or city</Label>
                  <input id="city" required minLength={2} maxLength={120} autoComplete="address-level2"
                    value={form.city} onChange={set("city")} className={field} />
                </div>
                <div>
                  <Label htmlFor="province" optional>Province</Label>
                  <input id="province" maxLength={120} autoComplete="address-level1"
                    value={form.province} onChange={set("province")} className={field} />
                </div>
              </div>
              <div>
                <Label htmlFor="services" optional>What you offer</Label>
                <input id="services" aria-describedby="services-hint" value={form.services} onChange={set("services")}
                  className={field} />
                <p id="services-hint" className="mt-1.5 text-sm text-cocoa-600">Separate with commas. We&apos;ll suggest some if you leave it empty.</p>
              </div>
            </fieldset>

            <hr className="border-cream-200" />

            <fieldset className="grid gap-4 border-0 p-0">
              <legend className="mb-1 font-display text-xl font-bold tracking-[-0.01em]">You</legend>
              <div>
                <Label htmlFor="owner_name">Your name</Label>
                <input id="owner_name" required minLength={2} maxLength={200} autoComplete="name"
                  value={form.owner_name} onChange={set("owner_name")} className={field} />
              </div>
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <Label htmlFor="owner_email">Your email</Label>
                  <input id="owner_email" type="email" required autoComplete="email" aria-describedby="email-hint"
                    value={form.owner_email} onChange={set("owner_email")} className={field} />
                </div>
                <div>
                  <Label htmlFor="owner_phone" optional>Mobile number</Label>
                  <input id="owner_phone" type="tel" maxLength={32} autoComplete="tel" placeholder="0917 123 4567"
                    value={form.owner_phone} onChange={set("owner_phone")} className={field} />
                </div>
              </div>
              <p id="email-hint" className="-mt-1 text-sm text-cocoa-600">We&apos;ll send your website&apos;s private link here.</p>
            </fieldset>

            {/* Honeypot: hidden from people, filled in by bots. */}
            <div aria-hidden="true" className="absolute -left-[9999px] h-px w-px overflow-hidden">
              <label htmlFor="website">Leave this empty</label>
              <input id="website" tabIndex={-1} autoComplete="off" value={form.website} onChange={set("website")} />
            </div>

            {error && <p role="alert" className="rounded-xl bg-red-50 px-4 py-3 text-base text-red-800 ring-1 ring-red-200">{error}</p>}

            <div>
              <button type="submit" disabled={busy}
                className="inline-flex h-14 w-full items-center justify-center gap-2.5 rounded-xl bg-brand-600 px-6 text-base font-semibold text-white transition-colors hover:bg-brand-700 disabled:cursor-progress disabled:bg-brand-600/70">
                {busy && <span aria-hidden="true" className="size-4 animate-spin rounded-full border-2 border-white border-t-transparent" />}
                {busy ? "Building your website…" : "Build my website"}
              </button>
              <p className="mt-3 text-center text-sm text-cocoa-600">
                Free. Nothing goes live until you claim it.{" "}
                <Link href="/#find" className="font-medium text-brand-700 underline underline-offset-2">Already got a link from us?</Link>
              </p>
            </div>
          </form>
        )}
      </main>
    </div>
  );
}

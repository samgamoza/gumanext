"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { BusinessDiscovery, EMPTY_DISCOVERY, type DiscoveryValue } from "@/components/business-discovery";
import { ClaimShell, claimTitle } from "@/components/claim-shell";
import { LegalLinks } from "@/components/legal-links";
import { MainButton, MainLink } from "@/components/main-action";
import { StepHeading } from "@/components/step-heading";
import { cx } from "@/components/ui";
import { ApiError, api, problemMessage } from "@/lib/api";
import { useFreeHelper } from "@/lib/free-helper";

const field =
  "h-12 w-full rounded-xl border border-stone-400 bg-white px-3.5 text-base text-ink placeholder:text-stone-600";

function Label({ htmlFor, children, optional }: { htmlFor: string; children: React.ReactNode; optional?: boolean }) {
  return (
    <label htmlFor={htmlFor} className="mb-1.5 flex items-baseline justify-between gap-3 text-sm font-medium text-ink">
      <span>{children}</span>
      {optional && <span className="text-xs font-normal text-stone-600">Optional</span>}
    </label>
  );
}

interface Form {
  business_name: string; country: string; city: string; province: string;
  owner_name: string; owner_email: string; owner_phone: string; website: string;
}

const EMPTY: Form = {
  business_name: "", country: "", city: "", province: "",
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
  const [moved, setMoved] = useState(false);  // between the form and "check your email", the heading takes the focus
  const helper = useFreeHelper();  // a free site answers its customers only when the assistant is on at claim
  const [kind, setKind] = useState<DiscoveryValue>(EMPTY_DISCOVERY);
  const [countries, setCountries] = useState<{ code: string; name: string }[]>([]);
  const [countriesFailed, setCountriesFailed] = useState(false);
  const loadCountries = useCallback(() => {
    setCountriesFailed(false);
    api<{ code: string; name: string }[]>("/public/countries", { auth: false, timeoutMs: 15_000 })
      .then(setCountries).catch(() => setCountriesFailed(true));
  }, []);
  useEffect(loadCountries, [loadCountries]);

  const set = (key: keyof Form) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
    setForm({ ...form, [key]: e.target.value });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (busy) return;
    if (!kind.category) {
      setError("Tell us what your business does, or choose its type from the list.");
      document.getElementById("business-kind")?.scrollIntoView({ block: "center" });
      return;
    }
    setBusy(true); setError("");
    try {
      await api("/public/site-requests", {
        auth: false, timeoutMs: 30_000,
        body: {
          business_name: form.business_name.trim(), category_key: kind.category.key, secondary_keys: kind.secondary,
          description: kind.description || null, classification_run_id: kind.runId, offerings: kind.offerings,
          country: form.country, city: form.city.trim(),
          province: form.province.trim() || null, owner_name: form.owner_name.trim(),
          owner_email: form.owner_email.trim(), owner_phone: form.owner_phone.trim() || null,
          services: kind.offerings.map((o) => o.name).slice(0, 12),
          website: form.website || null,
        },
      });
      setMoved(true); setSentTo(form.owner_email.trim());
      window.scrollTo({ top: 0 });
    } catch (err) {
      setError(requestError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <ClaimShell width="max-w-6xl" overlap={sentTo ? "always" : "lg"}
      aside={<Link prefetch={false} href="/login" className="-mx-3 inline-flex min-h-11 items-center rounded-full px-3 font-medium hover:bg-white/15">Sign in</Link>}
      title={
        <div className="max-w-xl lg:max-w-[42%]">
          <StepHeading key={sentTo ? "sent" : "form"} as="h1" focus={moved} title={sentTo ? "Check your email" : undefined} className={claimTitle}>
            {sentTo ? "Check your email" : "Get your free website"}
          </StepHeading>
          {!sentTo && (
            <p className="mt-4 text-lg leading-relaxed text-ube-100">
              {helper && <><strong className="font-semibold text-white">A free website that answers your customers for you.</strong>{" "}</>}
              No message from us yet? Tell us about your business. We&apos;ll build its website, then email you a private
              link to it.
            </p>
          )}
        </div>
      }>
      <div className={cx("grid grid-cols-[minmax(0,1fr)] gap-10 pb-10 lg:gap-16", sentTo ? "max-w-3xl" : "lg:grid-cols-[minmax(0,0.8fr)_minmax(0,1.2fr)]")}>
        {!sentTo && (
              <ol className="grid max-w-md content-start gap-5 lg:pt-40">
                {[
                  ["Tell us about your business", "Its name, what you do and where you are."],
                  ["We build your website", "With your services, your town and a call button."],
                  ["You get a private link", "Look it over, fix anything, and claim it for free. Nothing goes live until you do."],
                ].map(([title, body], i) => (
                  <li key={title} className="grid grid-cols-[2.25rem_1fr] gap-3">
                    <span aria-hidden="true" className="grid size-9 place-items-center rounded-full bg-ube-900 font-display text-[0.9375rem] font-bold text-white">
                      {i + 1}
                    </span>
                    <span>
                      <span className="block font-semibold">{title}</span>
                      <span className="block text-base leading-relaxed text-stone-700">{body}</span>
                    </span>
                  </li>
                ))}
              </ol>
        )}

        {sentTo ? (
          <div role="status" className="self-start rounded-2xl bg-white p-6 shadow-[0_1.5rem_4rem_-2rem_rgb(2_27_75/0.5)] ring-1 ring-line sm:p-8">
            <p className="text-lg leading-relaxed">
              We&apos;re building your website now and will send a private link to{" "}
              <strong className="font-semibold [overflow-wrap:anywhere]">{sentTo}</strong> within a few minutes.
            </p>
            <ul className="mt-5 grid gap-2.5 text-base leading-relaxed text-stone-700">
              <li>Open the link to see your website, fix anything we got wrong, and claim it.</li>
              <li>Claiming is free. Your website goes live when you claim it{helper ? ", with an assistant that answers your visitors' questions. You can switch it off any time." : "."}</li>
              <li>Nothing in your inbox? Look in your spam or promotions folder.</li>
            </ul>
            <div className="mt-7 flex flex-wrap gap-3">
              <MainLink href="/">Back to the home page</MainLink>
              <button
                type="button"
                onClick={() => { setMoved(true); setSentTo(""); setKind(EMPTY_DISCOVERY); setForm({ ...EMPTY, country: form.country, owner_name: form.owner_name, owner_email: form.owner_email, owner_phone: form.owner_phone }); }}
                className="inline-flex h-12 items-center rounded-xl px-4 text-base font-medium text-stone-700 ring-1 ring-line hover:bg-stone-100"
              >
                Add another business
              </button>
            </div>
          </div>
        ) : (
          <form onSubmit={submit} className="grid gap-6 self-start rounded-2xl bg-white p-6 shadow-[0_1.5rem_4rem_-2rem_rgb(2_27_75/0.5)] ring-1 ring-line sm:p-8 lg:-mt-52">
            <fieldset className="grid gap-4 border-0 p-0">
              <legend className="mb-1 font-display text-lg font-bold tracking-[-0.01em]">Your business</legend>
              <div>
                <Label htmlFor="business_name">Business name</Label>
                <input id="business_name" required minLength={2} maxLength={255} autoComplete="organization"
                  value={form.business_name} onChange={set("business_name")} className={field} />
              </div>
              <div>
                <Label htmlFor="country">Country</Label>
                <select id="country" required autoComplete="country" aria-describedby="country-hint"
                  value={form.country} onChange={set("country")} className={field}>
                  <option value="">Choose your country</option>
                  {countries.map((c) => <option key={c.code} value={c.code}>{c.name}</option>)}
                </select>
                <p id="country-hint" className="mt-1.5 text-sm text-stone-600">If yours isn&apos;t listed, we can&apos;t make websites there yet.</p>
                {countriesFailed && (
                  <p role="alert" className="mt-1.5 text-base text-red-800">
                    We couldn&apos;t load the list of countries.{" "}
                    <button type="button" onClick={loadCountries} className="min-h-11 font-medium underline underline-offset-2">Try again</button>
                  </p>
                )}
              </div>
              <div id="business-kind">
                <BusinessDiscovery value={kind} onChange={setKind} businessName={form.business_name} country={form.country} />
              </div>
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <Label htmlFor="city">Town or city</Label>
                  <input id="city" required minLength={2} maxLength={120} autoComplete="address-level2"
                    value={form.city} onChange={set("city")} className={field} />
                </div>
                <div>
                  <Label htmlFor="province" optional>State or region</Label>
                  <input id="province" maxLength={120} autoComplete="address-level1"
                    value={form.province} onChange={set("province")} className={field} />
                </div>
              </div>
            </fieldset>

            <hr className="border-line" />

            <fieldset className="grid gap-4 border-0 p-0">
              <legend className="mb-1 font-display text-lg font-bold tracking-[-0.01em]">You</legend>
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
                  <p id="email-hint" className="mt-1.5 text-sm text-stone-600">We&apos;ll send your website&apos;s private link here.</p>
                </div>
                <div>
                  <Label htmlFor="owner_phone" optional>Mobile number</Label>
                  <input id="owner_phone" type="tel" inputMode="tel" maxLength={32} autoComplete="tel" placeholder="+1 202 555 0123" aria-describedby="phone-hint"
                    value={form.owner_phone} onChange={set("owner_phone")} className={field} />
                  <p id="phone-hint" className="mt-1.5 text-sm text-stone-600">Start with + and your country code.</p>
                </div>
              </div>
            </fieldset>

            {/* Honeypot: hidden from people, filled in by bots. */}
            <div aria-hidden="true" className="absolute -left-[9999px] h-px w-px overflow-hidden">
              <label htmlFor="website">Leave this empty</label>
              <input id="website" tabIndex={-1} autoComplete="off" value={form.website} onChange={set("website")} />
            </div>

            {error && <p role="alert" className="rounded-xl bg-red-50 px-4 py-3 text-base text-red-800 ring-1 ring-red-200">{error}</p>}

            <div>
              <MainButton type="submit" busy={busy} className="min-h-14">
                {busy && <span aria-hidden="true" className="size-4 rounded-full motion-safe:animate-spin border-2 border-current border-t-transparent" />}
                {busy ? "Building your website…" : "Build my website"}
              </MainButton>
              <p className="mt-3 text-center text-sm text-stone-600">
                Free. Nothing goes live until you claim it.
              </p>
              <Link prefetch={false} href="/#find" className="mx-auto mt-1 flex min-h-11 w-fit items-center text-sm font-medium text-ube-700 underline underline-offset-2">Already got a link from us?</Link>
              <div className="mt-2 text-center"><LegalLinks /></div>
            </div>
          </form>
        )}
      </div>
    </ClaimShell>
  );
}

"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { preload } from "react-dom";
import { ClaimAssistant } from "@/components/claim-assistant";
import { ClaimForm, type ClaimStarted } from "@/components/claim-form";
import { display } from "@/components/landing-font";
import { WhyThisSite } from "@/components/claim-trust";
import { BrandLogo } from "@/components/logo";
import { MainLink } from "@/components/main-action";
import { ExpiredLink } from "@/components/private-link";
import { Bone, LoadProblem, Loading } from "@/components/public-states";
import { Alert, Button, Card, Field, Input, Textarea, cx } from "@/components/ui";
import { API_URL, ApiError, api, problemMessage } from "@/lib/api";
import { useFreeHelper } from "@/lib/free-helper";
import type { StartDetails, StartInfo } from "@/lib/types";

// Private claim link (owner-triggered publishing): the owner sees their private draft, confirms their details,
// and claims it. Verifying with the email or phone we have on record publishes the site at once.

interface DetailsForm { name: string; description: string; address: string; facebook: string; services: string; phone: string; email: string }

function toForm(d: StartDetails): DetailsForm {
  return {
    name: d.name, description: d.description ?? "", address: d.address ?? "", facebook: d.facebook ?? "",
    services: d.services.join(", "), phone: d.phone ?? "", email: d.email ?? "",
  };
}

/** Only the fields the owner changed, shaped for the PATCH body. */
function changedFields(details: DetailsForm, saved: DetailsForm): Record<string, unknown> {
  const changed: Record<string, unknown> = {};
  for (const key of Object.keys(details) as (keyof DetailsForm)[]) {
    if (details[key] === saved[key]) continue;
    changed[key] = key === "services"
      ? details.services.split(",").map((s) => s.trim()).filter(Boolean)
      : details[key] || null;
  }
  return changed;
}

const TIMEOUT = 15_000;

// The owner's own site is the point of this page, so on a phone it sits right under the headline and fills most of
// the first screen without reaching the claim bar. It is a window onto the site, not a second page to scroll.
const PREVIEW_HEIGHT = "h-[min(46svh,24rem)] sm:h-[min(60svh,34rem)] lg:h-[calc(100dvh-16rem)] lg:min-h-[32rem]";

/** What the owner should know before deciding: free, private, fine to ignore, and what the assistant does. */
function Reassurance({ expiresAt, helper }: { expiresAt: string; helper: boolean }) {
  return (
    <div className="grid gap-3">
      <WhyThisSite expiresAt={expiresAt} />
      {helper && (
        <p className="text-sm leading-relaxed text-stone-700">
          Your website comes with an assistant that answers your visitors&apos; questions, using only the details you
          confirm here. You can switch it off any time.
        </p>
      )}
    </div>
  );
}

interface LoadFailure { kind: "expired" | "unknown" | "other"; title: string; message: string }

function loadFailure(err: unknown): LoadFailure {
  if (err instanceof ApiError && err.status === 410) {
    return { kind: "expired", title: "", message: "" };  // ExpiredLink has its own words
  }
  if (err instanceof ApiError && err.status === 404) {
    return { kind: "unknown", title: "We couldn't find this link", message: "Part of it may be missing. Open it again from the text or email we sent you. If that doesn't work, find your website by its address and we'll send the link again." };
  }
  return { kind: "other", title: "We couldn't open your website", message: problemMessage(err) };
}

export default function StartPage() {
  const { token } = useParams<{ token: string }>();
  // Asks the browser for the website while the scripts are still arriving, so the request below finds it waiting. The
  // server must not ask itself: opening a link counts as the owner's click, and message apps fetch pages for previews.
  preload(`${API_URL}/api/v1/public/start/${token}`, { as: "fetch", crossOrigin: "anonymous" });
  const [info, setInfo] = useState<StartInfo | null>(null);
  const [loadError, setLoadError] = useState<LoadFailure | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [details, setDetails] = useState<DetailsForm | null>(null);
  const [saved, setSaved] = useState<DetailsForm | null>(null);
  const [previewKey, setPreviewKey] = useState(0);
  const [notice, setNotice] = useState("");
  const [detailsError, setDetailsError] = useState("");
  const [busy, setBusy] = useState<"" | "save">("");
  const claimRef = useRef<HTMLDivElement>(null);
  const [claimInView, setClaimInView] = useState(false);
  const [inReview, setInReview] = useState(false);
  const onReview = useCallback(() => setInReview(true), []);
  const helper = useFreeHelper();  // a free site answers its customers only when the assistant is on at claim

  useEffect(() => {
    setLoadError(null);
    api<StartInfo>(`/public/start/${token}`, { auth: false, timeoutMs: TIMEOUT })
      .then((data) => { setInfo(data); setDetails(toForm(data.details)); setSaved(toForm(data.details)); })
      .catch((err) => setLoadError(loadFailure(err)));
  }, [token, attempt]);

  // The mobile claim bar steps aside once the claim form itself is on screen.
  useEffect(() => {
    const el = claimRef.current;
    if (!el) return;
    const io = new IntersectionObserver(([entry]) => setClaimInView(entry.isIntersecting), { threshold: 0.15 });
    io.observe(el);
    return () => io.disconnect();
  }, [info]);

  /** Saves pending detail edits, if any. Throws when the save fails. */
  async function persistDetails(): Promise<void> {
    if (!details || !saved) return;
    const changed = changedFields(details, saved);
    if (!Object.keys(changed).length) return;
    const data = await api<StartInfo>(`/public/start/${token}/details`, { method: "PATCH", auth: false, body: changed, timeoutMs: TIMEOUT });
    setInfo(data); setDetails(toForm(data.details)); setSaved(toForm(data.details));
    setPreviewKey((k) => k + 1);
  }

  async function saveDetails(e: React.FormEvent) {
    e.preventDefault();
    if (!details || !saved) return;
    if (!Object.keys(changedFields(details, saved)).length) { setNotice(""); setDetailsError("Nothing has changed yet. Edit a field, then save."); return; }
    setBusy("save"); setDetailsError(""); setNotice("");
    try {
      await persistDetails();
      setNotice("Saved. The preview shows your changes.");
    } catch (err) {
      setDetailsError(problemMessage(err));
    } finally {
      setBusy("");
    }
  }

  if (loadError) {
    return (
      <div className={cx(display.variable, "theme-gn theme-claim mx-auto max-w-xl px-5 py-10")}>
        <BrandLogo />
        <main className="mt-10">
          {loadError.kind === "expired" ? <ExpiredLink token={token} /> : (
            <LoadProblem title={loadError.title} message={loadError.message} onRetry={loadError.kind === "other" ? () => setAttempt((n) => n + 1) : undefined} />
          )}
          {loadError.kind === "unknown" && (
            <div className="mt-5 grid gap-1.5 text-base font-medium sm:justify-items-start">
              <MainLink href="/#find">Find my website</MainLink>
              <Link prefetch={false} href="/get-started" className="inline-flex min-h-11 items-center justify-center text-brand-700 underline underline-offset-2">Or tell us about your business</Link>
            </div>
          )}
        </main>
      </div>
    );
  }
  if (!info || !details || !saved) {
    return (
      <div className="theme-gn theme-claim mx-auto max-w-7xl px-5 pt-6">
        <BrandLogo />
        <Loading label="Opening your website…">
          <div className="mt-8 grid gap-6 lg:grid-cols-[minmax(0,1fr)_400px] lg:gap-8">
            <div className="grid content-start gap-5">
              <Bone className="h-10 w-4/5 max-w-xl" />
              <Bone className="h-5 w-40" />
              <Bone className="h-12 w-full" />
              <Bone className={cx(PREVIEW_HEIGHT, "w-full rounded-xl")} />
            </div>
            <Bone className="hidden h-96 rounded-xl lg:block" />
          </div>
        </Loading>
      </div>
    );
  }

  const place = [info.city, info.province].filter(Boolean).join(", ");
  const set = (key: keyof DetailsForm) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
    setDetails({ ...details, [key]: e.target.value });
  const claimed = info.status === "claimed";
  const unsaved = Object.keys(changedFields(details, saved)).length > 0;
  const underReview = inReview || info.pending_claim === "manual_review";
  const showClaimBar = !claimed && !underReview && !claimInView;

  return (
    <div className={cx(display.variable, "theme-gn theme-claim mx-auto max-w-7xl px-5 pb-28 pt-6 lg:pb-10")}>
      <header className="flex flex-wrap items-center justify-between gap-3">
        <BrandLogo />
        {!claimed && <span className="inline-flex items-center gap-1.5 text-xs text-stone-600">
          <svg viewBox="0 0 16 16" aria-hidden="true" className="size-3.5">
            <path d="M4.5 7V5a3.5 3.5 0 0 1 7 0v2M3.5 7h9v6.5h-9z" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" />
          </svg>
          Private. Only people with this link can see it.
        </span>}
      </header>

      <main className="mt-5 grid grid-cols-[minmax(0,1fr)] gap-6 lg:mt-8 lg:grid-cols-[minmax(0,1fr)_400px] lg:gap-8">
        <div className="grid content-start gap-5">
          <div>
            <h1 className="text-balance font-display text-3xl font-bold tracking-[-0.02em] sm:text-4xl">
              {claimed ? `${info.business_name} is claimed` : `Your website is ready, ${info.business_name}`}
            </h1>
            {place && <p className="mt-1.5 text-stone-600">{place}</p>}
            {!claimed && (
              <p className="mt-3 max-w-2xl text-pretty text-lg leading-relaxed text-stone-700">
                {underReview
                  ? "We made this for you. Look it over while we check the claim."
                  : "We made this for you. Look it over, and claim it if you like it."}
              </p>
            )}
          </div>

          <div id="preview" className="scroll-mt-4 overflow-hidden rounded-xl border border-line bg-white">
            <div className="flex items-center justify-between gap-3 border-b border-line px-4 text-sm text-stone-600">
              <span className="truncate">Preview of your website</span>
              <a href={info.preview_url} target="_blank" rel="noopener noreferrer"
                className="inline-flex min-h-11 shrink-0 items-center gap-1 rounded px-1 text-sm font-medium text-brand-700 underline underline-offset-2">
                Open full size
                <svg viewBox="0 0 16 16" aria-hidden="true" className="size-3.5">
                  <path d="M6 3.5H3.5v9h9V10M9 3.5h3.5V7M12.5 3.5 7.5 8.5" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
              </a>
            </div>
            <div className="relative">
              {/* Out of the tab order so a keyboard visitor isn't walked through every link of the site; "Open
                  full size" above is the way in. Below 1024px it also ignores touch, so a thumb swipe scrolls
                  this page instead of getting caught inside the preview, and a tap opens the site full size. */}
              <iframe
                key={previewKey}
                src={info.preview_url}
                title={`Preview of the ${info.business_name} website`}
                tabIndex={-1}
                className={cx("block w-full max-lg:pointer-events-none", PREVIEW_HEIGHT)}
                sandbox="allow-same-origin allow-scripts"
                referrerPolicy="no-referrer"
              />
              <a href={info.preview_url} target="_blank" rel="noopener noreferrer" aria-hidden="true" tabIndex={-1}
                className="absolute inset-0 lg:hidden" />
            </div>
          </div>

          {/* After the site, not before it: seeing their own site is what answers "is this real?". */}
          {!claimed && <Reassurance expiresAt={info.expires_at} helper={helper} />}
        </div>

        <div className="grid grid-cols-[minmax(0,1fr)] content-start gap-5 lg:sticky lg:top-6">
          {claimed ? (
            <Card>
              <h2 className="font-display text-2xl font-bold tracking-[-0.015em]">It&apos;s online</h2>
              <p className="mt-3 text-base leading-relaxed text-stone-700">This website has been claimed. Is it yours? Sign in to change it.</p>
              <MainLink href="/login" className="mt-5 w-full">Sign in</MainLink>
            </Card>
          ) : (
            <>
              <div ref={claimRef} id="claim" className="scroll-mt-6">
                <ClaimForm
                  storageKey={`gw-claim:${token}`}
                  methods={info.masked_phone ? ["sms", "email"] : ["email", "sms"]}
                  maskedEmail={info.masked_email}
                  maskedPhone={info.masked_phone}
                  willPublish
                  pending={info.pending_claim ? { inReview: info.pending_claim === "manual_review", since: info.pending_claim_since } : undefined}
                  onReview={onReview}
                  beforeStart={async () => {
                    // Edits the owner made but didn't save go out with the claim instead of being dropped.
                    try { await persistDetails(); }
                    catch (err) { throw new Error(`We couldn't save your changes to the details: ${problemMessage(err)}`); }
                  }}
                  start={(body) => api<ClaimStarted>(`/public/start/${token}/claim`, { auth: false, timeoutMs: TIMEOUT, body })}
                  note={unsaved ? <p className="text-sm text-stone-600">Your changes to the details below will be saved when you continue.</p> : undefined}
                />
              </div>

              <ClaimAssistant token={token} />

              <details className="group rounded-xl border border-line bg-white">
                <summary className="flex cursor-pointer list-none items-center justify-between gap-3 rounded-xl px-5 py-3.5 [&::-webkit-details-marker]:hidden">
                  <span>
                    <span className="block text-sm font-semibold">Fix your details</span>
                    <span className="block text-xs text-stone-600">Name, services, address, phone and more</span>
                  </span>
                  <svg viewBox="0 0 16 16" aria-hidden="true" className="size-4 shrink-0 text-stone-500 transition-transform duration-200 ease-(--ease-out-expo) group-open:rotate-180">
                    <path d="M4 6l4 4 4-4" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" />
                  </svg>
                </summary>
                <form onSubmit={saveDetails} className="grid grid-cols-[minmax(0,1fr)] gap-3 border-t border-line p-5">
                  <Field label="Business name"><Input required minLength={2} autoComplete="organization" value={details.name} onChange={set("name")} /></Field>
                  <Field label="Services" hint="Separate with commas."><Input value={details.services} onChange={set("services")} /></Field>
                  <Field label="About your business"><Textarea rows={3} maxLength={2000} value={details.description} onChange={set("description")} /></Field>
                  <Field label="Address"><Input autoComplete="street-address" value={details.address} onChange={set("address")} /></Field>
                  <Field label="Phone" hint={info.masked_phone ? "Fill this in only to use a different number." : undefined}>
                    <Input type="tel" inputMode="tel" autoComplete="tel" placeholder={info.masked_phone ? `Using the number ending ${info.masked_phone.slice(-4)}` : undefined} value={details.phone} onChange={set("phone")} />
                  </Field>
                  <Field label="Email" hint={info.masked_email ? "Fill this in only to use a different address." : undefined}>
                    <Input type="email" autoComplete="email" placeholder={info.masked_email ? `Using ${info.masked_email}` : undefined} value={details.email} onChange={set("email")} />
                  </Field>
                  <Field label="Facebook page"><Input value={details.facebook} onChange={set("facebook")} /></Field>
                  {notice && <Alert tone="green">{notice} <a href="#preview" className="py-3 font-medium underline underline-offset-2">See it</a></Alert>}
                  <Alert>{detailsError}</Alert>
                  <Button type="submit" variant="secondary" busy={busy === "save"} className="h-auto! min-h-11 whitespace-normal! py-2">Save and update preview</Button>
                </form>
              </details>
            </>
          )}
        </div>
      </main>

      {/* Always mounted, so it slides away when the claim form comes into view and back when it leaves,
          instead of blinking. It leaves faster than it arrives. */}
      {!claimed && (
        <div inert={!showClaimBar} aria-hidden={!showClaimBar}
          className={cx("fixed inset-x-0 bottom-0 z-10 border-t border-line bg-white px-5 pb-[max(0.75rem,env(safe-area-inset-bottom))] pt-3 transition-transform ease-(--ease-out-expo) lg:hidden",
            showClaimBar ? "translate-y-0 duration-300" : "translate-y-full duration-200")}>
          <MainLink href="#claim" className="w-full">Claim my website, free</MainLink>
        </div>
      )}
    </div>
  );
}

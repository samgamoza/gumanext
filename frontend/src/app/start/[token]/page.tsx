"use client";

import { useParams, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { ClaimAssistant } from "@/components/claim-assistant";
import { WhyThisSite } from "@/components/claim-trust";
import { BrandLogo } from "@/components/logo";
import { Bone, LoadProblem, Loading } from "@/components/public-states";
import { Alert, Button, Card, Field, Input, Textarea } from "@/components/ui";
import { ApiError, api, problemMessage, tokens } from "@/lib/api";
import type { StartDetails, StartInfo, TokenPair } from "@/lib/types";

// Private claim link (owner-triggered publishing): the owner sees their private draft, confirms their details,
// and claims it. Verifying with the email or phone we have on record publishes the site at once.

type Method = "email" | "sms";
interface Started { claim_id: string; status: string; method: Method; message: string }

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

interface LoadFailure { title: string; message: string; retry: boolean }

function loadFailure(err: unknown): LoadFailure {
  if (err instanceof ApiError && err.status === 410) {
    return { title: "This link has expired", message: "Reply to our email and we'll send you a new one.", retry: false };
  }
  if (err instanceof ApiError && err.status === 404) {
    return { title: "We couldn't find this link", message: "Please check that you copied all of it from our email.", retry: false };
  }
  return { title: "We couldn't open your website", message: problemMessage(err), retry: true };
}

export default function StartPage() {
  const { token } = useParams<{ token: string }>();
  const router = useRouter();
  const [info, setInfo] = useState<StartInfo | null>(null);
  const [loadError, setLoadError] = useState<LoadFailure | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [details, setDetails] = useState<DetailsForm | null>(null);
  const [saved, setSaved] = useState<DetailsForm | null>(null);
  const [previewKey, setPreviewKey] = useState(0);
  const [claimant, setClaimant] = useState({ name: "", email: "", phone: "" });
  const [method, setMethod] = useState<Method>("email");
  const [started, setStarted] = useState<Started | null>(null);
  const [otp, setOtp] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [detailsError, setDetailsError] = useState("");
  const [busy, setBusy] = useState<"" | "save" | "claim" | "verify">("");
  const claimRef = useRef<HTMLDivElement>(null);
  const [claimInView, setClaimInView] = useState(false);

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
    if (!Object.keys(changedFields(details, saved)).length) { setNotice("Nothing has changed yet."); return; }
    setBusy("save"); setDetailsError(""); setNotice("");
    try {
      await persistDetails();
      setNotice("Saved. The preview now shows your changes.");
    } catch (err) {
      setDetailsError(problemMessage(err));
    } finally {
      setBusy("");
    }
  }

  async function claim(e: React.FormEvent) {
    e.preventDefault();
    setBusy("claim"); setError("");
    // Edits the owner made but didn't save go out with the claim instead of being dropped.
    try {
      await persistDetails();
    } catch (err) {
      setError(`We couldn't save your changes to the details: ${problemMessage(err)}`);
      setBusy("");
      return;
    }
    try {
      setStarted(await api<Started>(`/public/start/${token}/claim`, {
        auth: false, timeoutMs: TIMEOUT,
        body: { claimant_name: claimant.name, claimant_email: claimant.email, claimant_phone: claimant.phone || null, method },
      }));
    } catch (err) {
      setError(problemMessage(err));
    } finally {
      setBusy("");
    }
  }

  async function verifyOtp(e: React.FormEvent) {
    e.preventDefault();
    if (!started) return;
    setBusy("verify"); setError("");
    try {
      const result = await api<{ status: string; message: string; tokens: TokenPair | null }>("/claims/verify", {
        auth: false, timeoutMs: TIMEOUT, body: { claim_id: started.claim_id, otp, password: password || null },
      });
      if (result.tokens) {
        tokens.set(result.tokens);
        router.replace("/portal");
      } else {
        setStarted({ ...started, status: result.status, message: result.message });
      }
    } catch (err) {
      setError(problemMessage(err));
    } finally {
      setBusy("");
    }
  }

  if (loadError) {
    return (
      <div className="theme-gz mx-auto max-w-xl px-5 py-10">
        <BrandLogo />
        <div className="mt-10">
          <LoadProblem title={loadError.title} message={loadError.message} onRetry={loadError.retry ? () => setAttempt((n) => n + 1) : undefined} />
        </div>
      </div>
    );
  }
  if (!info || !details || !saved) {
    return (
      <div className="theme-gz mx-auto max-w-7xl px-5 pt-6">
        <BrandLogo />
        <Loading label="Opening your website…">
          <div className="mt-8 grid gap-6 lg:grid-cols-[minmax(0,1fr)_400px] lg:gap-8">
            <div className="grid content-start gap-5">
              <Bone className="h-10 w-4/5 max-w-xl" />
              <Bone className="h-5 w-40" />
              <Bone className="h-12 w-full" />
              <Bone className="h-[58svh] w-full rounded-xl lg:h-[calc(100dvh-16rem)]" />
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
  const showClaimBar = !claimed && !started && !claimInView;

  return (
    <div className="theme-gz mx-auto max-w-7xl px-5 pb-28 pt-6 lg:pb-10">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <BrandLogo />
        <span className="inline-flex items-center gap-1.5 text-xs text-stone-600">
          <svg viewBox="0 0 16 16" aria-hidden="true" className="size-3.5">
            <path d="M4.5 7V5a3.5 3.5 0 0 1 7 0v2M3.5 7h9v6.5h-9z" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" />
          </svg>
          Private preview. Only people with this link can see it.
        </span>
      </header>

      <div className="mt-8 grid gap-6 lg:grid-cols-[minmax(0,1fr)_400px] lg:gap-8">
        <div className="grid content-start gap-5">
          <div>
            <h1 className="text-balance text-3xl font-semibold tracking-tight sm:text-4xl">
              {claimed ? `${info.business_name} is claimed` : `Your website is ready, ${info.business_name}`}
            </h1>
            {place && <p className="mt-1.5 text-stone-600">{place}</p>}
            {!claimed && (
              <p className="mt-4 max-w-2xl text-pretty text-lg leading-relaxed text-stone-700">
                We made this for you. Take a look, fix anything we got wrong, and claim it when you&apos;re happy.
              </p>
            )}
          </div>

          {!claimed && <WhyThisSite expiresAt={info.expires_at} />}

          <div className="overflow-hidden rounded-xl border border-line bg-white">
            <div className="flex items-center justify-between gap-3 border-b border-line px-4 py-2 text-xs text-stone-600">
              <span className="truncate">Preview of your website</span>
              <a href={info.preview_url} target="_blank" rel="noopener noreferrer"
                className="inline-flex shrink-0 items-center gap-1 rounded py-1 font-medium text-brand-700 hover:underline">
                Open full size
                <svg viewBox="0 0 16 16" aria-hidden="true" className="size-3.5">
                  <path d="M6 3.5H3.5v9h9V10M9 3.5h3.5V7M12.5 3.5 7.5 8.5" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
              </a>
            </div>
            <iframe
              key={previewKey}
              src={info.preview_url}
              title={`Preview of the ${info.business_name} website`}
              className="block h-[58svh] w-full lg:h-[calc(100dvh-16rem)] lg:min-h-[32rem]"
              sandbox="allow-same-origin allow-scripts"
              referrerPolicy="no-referrer"
            />
          </div>
        </div>

        <div className="grid content-start gap-5 lg:sticky lg:top-6">
          {claimed ? (
            <Alert tone="green">This website has been claimed and is live. The owner can sign in to manage it.</Alert>
          ) : (
            <>
              <div ref={claimRef} id="claim" className="scroll-mt-6">
                <Card title="Claim your website">
                  {info.pending_claim && !started && (
                    <div className="mb-4"><Alert tone="amber">A claim for this business is already in progress. Check your email or phone.</Alert></div>
                  )}
                  {!started ? (
                    <form onSubmit={claim} className="grid gap-3">
                      <Field label="Your name">
                        <Input required minLength={2} autoComplete="name" value={claimant.name} onChange={(e) => setClaimant({ ...claimant, name: e.target.value })} />
                      </Field>
                      <Field label="Your email" hint={info.masked_email ? `Use ${info.masked_email} (the address we wrote to) and your site goes live right away.` : undefined}>
                        <Input type="email" required autoComplete="email" value={claimant.email} onChange={(e) => setClaimant({ ...claimant, email: e.target.value })} />
                      </Field>
                      <fieldset className="grid gap-2 text-sm">
                        <legend className="mb-1.5 font-medium">Confirm it&apos;s you by</legend>
                        {([["email", "Email link"], ["sms", `SMS code${info.masked_phone ? ` to the number ending ${info.masked_phone.slice(-4)}` : ""}`]] as [Method, string][]).map(([value, label]) => (
                          <label key={value} className="flex min-h-9 items-center gap-2.5">
                            <input type="radio" name="method" value={value} checked={method === value} onChange={() => setMethod(value)} className="size-4 accent-brand-600" />
                            {label}
                          </label>
                        ))}
                      </fieldset>
                      {method === "sms" && (
                        <Field label="Mobile number">
                          <Input type="tel" required autoComplete="tel" value={claimant.phone} onChange={(e) => setClaimant({ ...claimant, phone: e.target.value })} />
                        </Field>
                      )}
                      {unsaved && (
                        <p className="text-xs text-stone-600">Your changes to the details below will be saved when you claim.</p>
                      )}
                      <Alert>{error}</Alert>
                      <Button type="submit" busy={busy === "claim"} className="h-11">Claim my website</Button>
                      <p className="text-xs text-stone-600">Free. Your website goes live when you claim it, and you can change anything afterwards.</p>
                    </form>
                  ) : started.method === "sms" && started.status === "pending_verification" ? (
                    <form onSubmit={verifyOtp} className="grid gap-3">
                      <p className="text-sm text-stone-600">{started.message}</p>
                      <Field label="6-digit code">
                        <Input inputMode="numeric" autoComplete="one-time-code" pattern="\d{6}" maxLength={6} required value={otp} onChange={(e) => setOtp(e.target.value)} />
                      </Field>
                      <Field label="Create a password" hint="At least 10 characters. Already have a Gumazeus account? Leave this empty.">
                        <Input type="password" minLength={10} autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} />
                      </Field>
                      <Alert>{error}</Alert>
                      <Button type="submit" busy={busy === "verify"} className="h-11">Verify and publish</Button>
                    </form>
                  ) : (
                    <Alert tone="green">{started.message}</Alert>
                  )}
                </Card>
              </div>

              <ClaimAssistant token={token} />

              <details className="group rounded-xl border border-line bg-white">
                <summary className="flex cursor-pointer list-none items-center justify-between gap-3 rounded-xl px-5 py-3.5 [&::-webkit-details-marker]:hidden">
                  <span>
                    <span className="block text-sm font-semibold">Fix your details</span>
                    <span className="block text-xs text-stone-600">Name, services, address, phone and more</span>
                  </span>
                  <svg viewBox="0 0 16 16" aria-hidden="true" className="size-4 shrink-0 text-stone-500 transition-transform group-open:rotate-180">
                    <path d="M4 6l4 4 4-4" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" />
                  </svg>
                </summary>
                <form onSubmit={saveDetails} className="grid gap-3 border-t border-line p-5">
                  <Field label="Business name"><Input required minLength={2} value={details.name} onChange={set("name")} /></Field>
                  <Field label="Services" hint="Separate with commas."><Input value={details.services} onChange={set("services")} /></Field>
                  <Field label="About your business"><Textarea rows={3} maxLength={2000} value={details.description} onChange={set("description")} /></Field>
                  <Field label="Address"><Input autoComplete="street-address" value={details.address} onChange={set("address")} /></Field>
                  <Field label="Phone" hint={info.masked_phone ? `We have ${info.masked_phone}. Fill this in only to use a different number.` : undefined}>
                    <Input type="tel" value={details.phone} onChange={set("phone")} />
                  </Field>
                  <Field label="Email" hint={info.masked_email ? `We have ${info.masked_email}. Fill this in only to use a different address.` : undefined}>
                    <Input type="email" value={details.email} onChange={set("email")} />
                  </Field>
                  <Field label="Facebook page"><Input value={details.facebook} onChange={set("facebook")} /></Field>
                  {notice && <Alert tone="green">{notice}</Alert>}
                  <Alert>{detailsError}</Alert>
                  <Button type="submit" variant="secondary" busy={busy === "save"}>Save and update preview</Button>
                </form>
              </details>
            </>
          )}
        </div>
      </div>

      {showClaimBar && (
        <div className="fixed inset-x-0 bottom-0 z-10 border-t border-line bg-white px-5 pb-[max(0.75rem,env(safe-area-inset-bottom))] pt-3 lg:hidden">
          <a href="#claim" className="flex h-12 w-full items-center justify-center rounded-lg bg-brand-600 text-sm font-medium text-white hover:bg-brand-700">
            Claim my website, free
          </a>
        </div>
      )}
    </div>
  );
}

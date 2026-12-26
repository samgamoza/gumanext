"use client";

import { useRouter } from "next/navigation";
import { type ReactNode, useCallback, useEffect, useId, useRef, useState } from "react";
import { ClaimInReview } from "@/components/claim-review";
import { LegalLinks } from "@/components/legal-links";
import { MainButton } from "@/components/main-action";
import { StepHeading } from "@/components/step-heading";
import { Alert, Card, cx } from "@/components/ui";
import { ApiError, api, problemMessage, tokens } from "@/lib/api";
import type { TokenPair } from "@/lib/types";

/**
 * The claim itself, shared by the private link (`/start/…`) and claiming by address (`/claim/…`), so both ask the
 * same things in the same words. Two steps: who you are and how to reach you, then proving it.
 *
 * Phone first: most owners arrive from a text, so an SMS code is the first choice and needs no email at all.
 * The step in progress is kept for this browser tab, so switching to the messages app to read the code and coming
 * back to a reloaded page does not lose it.
 */

export type ClaimMethod = "sms" | "email" | "business_identity";

export interface ClaimStarted {
  claim_id: string; status: string; method: ClaimMethod; message: string;
  sent_to: string | null; needs_password: boolean;
  /** Confirming hands the claim to our team instead of finishing it. */
  needs_review: boolean;
}

export interface ClaimBody {
  claimant_name: string; claimant_email: string | null; claimant_phone: string | null; method: ClaimMethod;
  evidence?: Record<string, string>;
}

interface Saved { started: ClaimStarted; body: ClaimBody }

const quiet = "gw-press inline-flex min-h-11 items-center rounded-lg px-2 text-sm font-medium tabular-nums text-ube-700 underline underline-offset-2 hover:text-ube-900 aria-disabled:text-stone-500 aria-disabled:no-underline";
const input = "h-12 w-full rounded-xl border border-stone-400 bg-white px-3.5 text-base text-ink placeholder:text-stone-500";
const RESEND_WAIT = 30;

/** Whether a typed number or email is plainly not the one on record, judged only from the masked hint the owner can
    already see. It can miss a near match, so the server still decides; it never raises a false alarm. */
function differsFromRecord(typed: string, masked: string | null, kind: "phone" | "email"): boolean {
  if (!masked) return false;
  if (kind === "phone") {
    const digits = typed.replace(/\D/g, "");
    return digits.length >= 10 && digits.slice(-4) !== masked.slice(-4);
  }
  const [local, domain] = typed.trim().toLowerCase().split("@");
  if (!local || !domain || !/\.[a-z]{2,}$/.test(domain)) return false;
  const [maskedLocal, maskedDomain] = masked.toLowerCase().split("@");
  return domain !== maskedDomain || local[0] !== maskedLocal[0];
}

function FieldBlock({ label, hint, error, children }: { label: string; hint?: ReactNode; error?: string; children: (ids: { id: string; describedBy?: string }) => ReactNode }) {
  const id = useId();
  const describedBy = [hint && `${id}-hint`, error && `${id}-error`].filter(Boolean).join(" ") || undefined;
  return (
    <div className="grid gap-1.5">
      <label htmlFor={id} className="text-sm font-medium">{label}</label>
      {children({ id, describedBy })}
      {hint && <p id={`${id}-hint`} className="text-sm leading-snug text-stone-600">{hint}</p>}
      {error && <p id={`${id}-error`} role="alert" className="text-sm font-medium text-red-700">{error}</p>}
    </div>
  );
}

export function ClaimForm({ storageKey, methods, maskedEmail, maskedPhone, willPublish, start, beforeStart, note, pending, onReview }: {
  storageKey: string;
  methods: ClaimMethod[];
  maskedEmail: string | null;
  maskedPhone: string | null;
  /** The site is a private draft that goes online when the claim is confirmed. */
  willPublish: boolean;
  start: (body: ClaimBody) => Promise<ClaimStarted>;
  /** Runs before the claim is sent (the private link saves pending detail edits here). */
  beforeStart?: () => Promise<void>;
  note?: ReactNode;
  /** A claim on this website that this browser tab did not start (or no longer remembers). */
  pending?: { inReview: boolean; since: string | null };
  /** This tab's claim is with our team. */
  onReview?: () => void;
}) {
  const router = useRouter();
  const [method, setMethod] = useState<ClaimMethod>(methods[0]);
  const [form, setForm] = useState({ name: "", email: "", phone: "", registration: "" });
  const [saved, setSaved] = useState<Saved | null>(null);
  const [otp, setOtp] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState<"" | "start" | "verify" | "resend">("");
  const [wait, setWait] = useState(0);
  const [resent, setResent] = useState(false);
  const [claimAnyway, setClaimAnyway] = useState(false);
  // Set once the owner has moved between steps: from then on, each new step takes the focus.
  const [moved, setMoved] = useState(false);
  const codeRef = useRef<HTMLInputElement>(null);

  const remember = useCallback((next: Saved | null) => {
    setSaved(next);
    try {
      if (next) window.sessionStorage.setItem(storageKey, JSON.stringify(next));
      else window.sessionStorage.removeItem(storageKey);
    } catch { /* a blocked store only means starting again after a reload */ }
  }, [storageKey]);

  // Pick up a claim this tab already started.
  useEffect(() => {
    try {
      const raw = window.sessionStorage.getItem(storageKey);
      if (raw) setSaved(JSON.parse(raw) as Saved);
    } catch { /* a blocked or corrupt store only means starting again */ }
  }, [storageKey]);

  // The link in the email opens another tab. When the owner comes back to this one, say where the claim really is
  // instead of still telling them to check their email.
  const claimId = saved?.started.status === "pending_verification" ? saved.started.claim_id : null;
  useEffect(() => {
    if (!claimId) return;
    let live = true;
    const check = () => {
      if (document.visibilityState !== "visible") return;
      api<{ status: string; message: string }>(`/claims/${claimId}/state`, { auth: false, timeoutMs: 15_000 })
        .then((now) => {
          if (!live || now.status === "pending_verification") return;
          setMoved(true);
          if (now.status === "manual_review") {
            setSaved((s) => {
              if (!s) return s;
              const next = { ...s, started: { ...s.started, ...now } };
              try { window.sessionStorage.setItem(storageKey, JSON.stringify(next)); } catch { /* see above */ }
              return next;
            });
          } else {
            remember(null);
            setError(now.message);
          }
        })
        .catch((err) => { if (live && err instanceof ApiError && err.status === 404) remember(null); });
    };
    check();
    document.addEventListener("visibilitychange", check);
    return () => { live = false; document.removeEventListener("visibilitychange", check); };
  }, [claimId, remember, storageKey]);

  const inReview = saved?.started.status === "manual_review";
  useEffect(() => { if (inReview) onReview?.(); }, [inReview, onReview]);

  useEffect(() => {
    if (wait <= 0) return;
    const timer = window.setTimeout(() => setWait(wait - 1), 1000);
    return () => window.clearTimeout(timer);
  }, [wait]);

  function bodyFromForm(): ClaimBody {
    const sms = method === "sms";
    return {
      claimant_name: form.name.trim(), method,
      claimant_email: sms ? null : form.email.trim(),
      claimant_phone: sms ? form.phone.trim() : null,
      ...(method === "business_identity" && { evidence: { registration_number: form.registration.trim() } }),
    };
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (busy) return;
    setBusy("start"); setError("");
    try {
      await beforeStart?.();
      const body = bodyFromForm();
      const started = await start(body);
      setMoved(true);
      remember({ started, body });
      setWait(RESEND_WAIT); setResent(false); setOtp(""); setPassword("");
    } catch (err) {
      setError(problemMessage(err));
    } finally {
      setBusy("");
    }
  }

  async function resend() {
    if (!saved || busy || wait > 0) return;
    setBusy("resend"); setError("");
    try {
      remember({ started: await start(saved.body), body: saved.body });
      setWait(RESEND_WAIT); setResent(true); setOtp("");
    } catch (err) {
      setError(problemMessage(err));
    } finally {
      setBusy("");
    }
  }

  /** Back to the first step, keeping what was typed. */
  function change() {
    if (saved) {
      setMethod(saved.body.method);
      setForm({ ...form, name: saved.body.claimant_name, email: saved.body.claimant_email ?? "", phone: saved.body.claimant_phone ?? "" });
    }
    setMoved(true); remember(null); setError(""); setResent(false);
  }

  async function verify(e: React.FormEvent) {
    e.preventDefault();
    if (!saved || busy) return;
    setBusy("verify"); setError("");
    try {
      const result = await api<{ status: string; message: string; tokens: TokenPair | null }>("/claims/verify", {
        auth: false, timeoutMs: 15_000, body: { claim_id: saved.started.claim_id, otp, password: password || null },
      });
      if (result.tokens) {
        try { window.sessionStorage.removeItem(storageKey); } catch { /* nothing to clean */ }
        tokens.set(result.tokens);
        router.replace("/portal");
      } else {
        setMoved(true);
        remember({ ...saved, started: { ...saved.started, status: result.status, message: result.message } });
      }
    } catch (err) {
      setError(problemMessage(err));
      codeRef.current?.focus();  // the message sits under the code, which is what needs another try
    } finally {
      setBusy("");
    }
  }

  const last4 = maskedPhone?.slice(-4);
  const methodLabel: Record<ClaimMethod, { title: string; detail: string }> = {
    sms: { title: "Text me a code", detail: "No email needed. The quickest way." },
    email: { title: "Email me a link", detail: "Open the link to finish." },
    business_identity: { title: "Check my business registration", detail: "Our team reviews it. This takes longer." },
  };
  const finish = saved?.started.needs_review ? "Confirm my claim" : willPublish ? "Publish my website" : "Claim my website";
  const elsewhere = "works too, but a person checks it first";
  const outcome = willPublish ? "the website goes online" : "we hand the website over";
  const reviewFirst = `A person on our team then checks your claim before ${outcome}.`;
  // A registration check always goes to our team and says so itself.
  const checkedFirst = method === "sms" ? differsFromRecord(form.phone, maskedPhone, "phone")
    : method === "email" && differsFromRecord(form.email, maskedEmail, "email");

  // --- Someone's claim is with our team, and this tab didn't make it ----------------------------------
  if (!saved && pending?.inReview && !claimAnyway) {
    const since = pending.since && new Date(pending.since).toLocaleDateString(undefined, { day: "numeric", month: "long" });
    return (
      <Card key="under-review" className="gw-enter">
        <div className="grid gap-3">
          <StepHeading title="Claim being checked">This website&apos;s claim is being checked</StepHeading>
          <p className="text-base leading-relaxed text-stone-700">
            {since ? `Someone claimed it on ${since}, and a` : "Someone claimed it, and a"} person on our team is checking
            that claim. The website stays private until it is approved.
          </p>
          <p className="text-base leading-relaxed text-stone-700">If that was you, there is nothing else to do for now.</p>
          <button type="button" className={cx(quiet, "-ml-2 justify-self-start")} onClick={() => { setMoved(true); setClaimAnyway(true); }}>
            It wasn&apos;t me. I want to claim it
          </button>
        </div>
      </Card>
    );
  }

  // --- Step 1: who you are and how to reach you -----------------------------------------------------
  if (!saved) {
    return (
      <Card key="form" className="gw-enter">
        <form onSubmit={submit} className="grid gap-5">
          <div>
            <StepHeading focus={moved}>Claim your website</StepHeading>
            <p className="mt-1 text-sm text-stone-600">Step 1 of 2: tell us who you are</p>
          </div>
          {pending && !pending.inReview && (
            <Alert tone="amber">
              A claim for this website was already started. If that was you, carry on: a new code or link replaces the
              old one. If it wasn&apos;t you, claim it here anyway, or ask our assistant for a person.
            </Alert>
          )}
          <FieldBlock label="Your name">
            {({ id }) => <input id={id} className={input} required minLength={2} autoComplete="name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />}
          </FieldBlock>

          <fieldset className="grid gap-2">
            <legend className="mb-2 text-sm font-medium">How should we confirm it&apos;s you?</legend>
            {methods.map((value) => (
              <label key={value} className={cx("flex min-h-14 cursor-pointer items-center gap-3 rounded-xl border px-3.5 py-2.5 transition-colors",
                method === value ? "border-ube-700 bg-ube-50" : "border-stone-300 bg-white hover:border-stone-400")}>
                <input type="radio" name="method" value={value} checked={method === value} onChange={() => { setMethod(value); setError(""); }} className="size-5 shrink-0 accent-ube-700" />
                <span>
                  <span className="block font-medium">{methodLabel[value].title}</span>
                  <span className="block text-sm text-stone-600">{methodLabel[value].detail}</span>
                </span>
              </label>
            ))}
          </fieldset>

          {method === "sms" ? (
            <FieldBlock label="Your mobile number"
              hint={`Start with + and your country code. ${last4 ? `Use the number ending ${last4} and the website is yours as soon as you enter the code. Another number ${elsewhere}.` : `We text a 6-digit code to this number. ${reviewFirst}`}`}>
              {({ id, describedBy }) => <input id={id} aria-describedby={describedBy} className={input} type="tel" inputMode="tel" required autoComplete="tel" placeholder="+1 202 555 0123" value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} />}
            </FieldBlock>
          ) : (
            <FieldBlock label="Your email"
              hint={method === "business_identity" ? "We send a link to this address to confirm it's yours. Our team then checks your registration." : maskedEmail ? <>Use <span className="[overflow-wrap:anywhere]">{maskedEmail}</span> and the website is yours as soon as you open the link. Another address {elsewhere}.</> : `We send a link to this address. ${reviewFirst}`}>
              {({ id, describedBy }) => <input id={id} aria-describedby={describedBy} className={input} type="email" required autoComplete="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />}
            </FieldBlock>
          )}
          {method === "business_identity" && (
            <FieldBlock label="Business registration number" hint="As printed on your registration certificate. We use it only to confirm the business is yours.">
              {({ id, describedBy }) => <input id={id} aria-describedby={describedBy} className={input} required value={form.registration} onChange={(e) => setForm({ ...form, registration: e.target.value })} />}
            </FieldBlock>
          )}

          {/* Said before they continue, not after they have done the work. Always mounted, so it is announced. */}
          <div aria-live="polite" className="empty:hidden">
            {checkedFirst && (
              <Alert tone="amber">
                That isn&apos;t the {method === "sms" ? "number" : "email"} we have for this business. You can carry on,
                and a person on our team will check your claim before {outcome}.
              </Alert>
            )}
          </div>
          {note}
          {error && <Alert>{error}</Alert>}
          <MainButton type="submit" busy={busy === "start"}>
            {busy === "start" ? (method === "sms" ? "Sending your code…" : "Sending your link…") : "Continue"}
          </MainButton>
          <p className="text-sm leading-relaxed text-stone-600">
            Claiming is free, and we never ask for bank or card details to claim. We use your number or email
            only to confirm it&apos;s you and to sign you in.
          </p>
          <LegalLinks />
        </form>
      </Card>
    );
  }

  const { started, body } = saved;

  // --- Step 2, by text: the code ----------------------------------------------------------------------
  if (started.method === "sms" && started.status === "pending_verification") {
    return (
      <Card key="code" className="gw-enter">
        <form onSubmit={verify} className="grid gap-5">
          <div>
            <StepHeading focus={moved} title="Enter your code">Enter your code</StepHeading>
            <p className="mt-1 text-sm text-stone-600">Step 2 of 2: confirm it&apos;s you</p>
          </div>
          <p className="text-base leading-relaxed text-stone-700">
            We sent a 6-digit code to the number ending <strong className="font-semibold tabular-nums">{started.sent_to}</strong>.
            It can take a minute to arrive.
          </p>
          {resent && !error && <Alert tone="green">A new code is on its way. The earlier one no longer works.</Alert>}
          <FieldBlock label="6-digit code" error={error || undefined}>
            {({ id, describedBy }) => <input ref={codeRef} id={id} aria-describedby={describedBy} aria-invalid={!!error} className={cx(input, "text-center font-mono text-2xl tracking-[0.3em]")} inputMode="numeric" autoComplete="one-time-code" pattern="\d{6}" maxLength={6} required value={otp} onChange={(e) => { setOtp(e.target.value.replace(/\D/g, "")); setError(""); }} />}
          </FieldBlock>
          {started.needs_password && (
            <FieldBlock label="Choose a password" hint="At least 10 characters. You use it with your mobile number to sign in and manage your website.">
              {({ id, describedBy }) => (
                <div className="relative">
                  <input id={id} aria-describedby={describedBy} className={cx(input, "pr-20")} type={showPassword ? "text" : "password"} required minLength={10} autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} />
                  <button type="button" onClick={() => setShowPassword(!showPassword)} aria-pressed={showPassword}
                    className="gw-press absolute inset-y-0 right-1 my-0.5 inline-flex min-w-16 items-center justify-center rounded-lg px-3 text-sm font-medium text-ube-700 hover:bg-ube-50">
                    {showPassword ? "Hide" : "Show"}
                  </button>
                </div>
              )}
            </FieldBlock>
          )}
          <MainButton type="submit" busy={busy === "verify"}>{busy === "verify" ? "Checking your code…" : finish}</MainButton>
          {started.needs_review
            ? <p className="text-sm leading-relaxed text-stone-600">A person on our team checks your claim after this.{willPublish && " Nothing goes online until it is approved."}</p>
            : willPublish && <p className="text-sm leading-relaxed text-stone-600">Your website goes online when you tap the button. You can change anything afterwards.</p>}
          <div className="flex flex-wrap gap-x-4 border-t border-line pt-3">
            <button type="button" className={quiet} onClick={resend} aria-disabled={wait > 0 || busy === "resend"}>
              {busy === "resend" ? "Sending…" : wait > 0 ? `Send a new code in ${wait}s` : "Send a new code"}
            </button>
            <button type="button" className={quiet} onClick={change}>Use a different number or email</button>
          </div>
        </form>
      </Card>
    );
  }

  // --- Step 2, by email: the link is in their inbox ---------------------------------------------------
  if (started.status === "pending_verification") {
    return (
      <Card key="email" className="gw-enter">
        <div className="grid gap-4">
          <div>
            <StepHeading focus={moved} title="Check your email">Check your email</StepHeading>
            <p className="mt-1 text-sm text-stone-600">Step 2 of 2: confirm it&apos;s you</p>
          </div>
          <p className="text-base leading-relaxed text-stone-700">
            We sent a link to <strong className="font-semibold [overflow-wrap:anywhere]">{body.claimant_email}</strong>. Open it to
            {started.needs_review ? " confirm it's you" : willPublish ? " publish your website" : " finish claiming your website"}. The link works for 48 hours.
          </p>
          {started.needs_review && (
            <p className="text-base leading-relaxed text-stone-700">
              After that, a person on our team checks {body.method === "business_identity" ? "your registration" : "your claim"}{" "}
              before {willPublish ? "the website goes online" : "handing the website over"}. We&apos;ll email you when it is approved.
            </p>
          )}
          <p className="text-sm leading-relaxed text-stone-600">Nothing after a few minutes? Look in your spam or promotions folder.</p>
          {resent && !error && <Alert tone="green">We sent the link again. Use the newest email; the earlier link no longer works.</Alert>}
          {error && <Alert>{error}</Alert>}
          <div className="flex flex-wrap gap-x-4 border-t border-line pt-3">
            <button type="button" className={quiet} onClick={resend} aria-disabled={wait > 0 || busy === "resend"}>
              {busy === "resend" ? "Sending…" : wait > 0 ? `Send it again in ${wait}s` : "Send it again"}
            </button>
            <button type="button" className={quiet} onClick={change}>Wrong address? Change it</button>
          </div>
        </div>
      </Card>
    );
  }

  // --- Confirmed, waiting for our team -----------------------------------------------------------------
  return (
    <Card key="review" className="gw-enter">
      <ClaimInReview focus={moved} message={started.message} willPublish={willPublish} />
    </Card>
  );
}

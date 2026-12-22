"use client";

import { useRouter } from "next/navigation";
import { useEffect, useId, useState } from "react";
import { Alert, Card, cx } from "@/components/ui";
import { api, problemMessage, tokens } from "@/lib/api";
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
}

export interface ClaimBody {
  claimant_name: string; claimant_email: string | null; claimant_phone: string | null; method: ClaimMethod;
  evidence?: Record<string, string>;
}

interface Saved { started: ClaimStarted; body: ClaimBody }

const action = "inline-flex min-h-12 w-full items-center justify-center gap-2 rounded-xl bg-mango-400 px-5 text-base font-semibold text-night-950 gw-press hover:bg-mango-300 disabled:opacity-60";
const quiet = "gw-press inline-flex min-h-11 items-center rounded-lg px-2 text-sm font-medium tabular-nums text-brand-700 underline underline-offset-2 hover:text-brand-900 disabled:text-stone-500 disabled:no-underline";
const input = "h-12 w-full rounded-xl border border-stone-400 bg-white px-3.5 text-base text-ink placeholder:text-stone-500";
const RESEND_WAIT = 30;

function FieldBlock({ label, hint, error, children }: { label: string; hint?: string; error?: string; children: (ids: { id: string; describedBy?: string }) => React.ReactNode }) {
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

export function ClaimForm({ storageKey, methods, maskedEmail, maskedPhone, willPublish, start, beforeStart, note }: {
  storageKey: string;
  methods: ClaimMethod[];
  maskedEmail: string | null;
  maskedPhone: string | null;
  /** The site is a private draft that goes online when the claim is confirmed. */
  willPublish: boolean;
  start: (body: ClaimBody) => Promise<ClaimStarted>;
  /** Runs before the claim is sent (the private link saves pending detail edits here). */
  beforeStart?: () => Promise<void>;
  note?: React.ReactNode;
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

  // Pick up a claim this tab already started.
  useEffect(() => {
    try {
      const raw = window.sessionStorage.getItem(storageKey);
      if (raw) setSaved(JSON.parse(raw) as Saved);
    } catch { /* a blocked or corrupt store only means starting again */ }
  }, [storageKey]);

  useEffect(() => {
    if (wait <= 0) return;
    const timer = window.setTimeout(() => setWait(wait - 1), 1000);
    return () => window.clearTimeout(timer);
  }, [wait]);

  function remember(next: Saved | null) {
    setSaved(next);
    try {
      if (next) window.sessionStorage.setItem(storageKey, JSON.stringify(next));
      else window.sessionStorage.removeItem(storageKey);
    } catch { /* see above */ }
  }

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
    setBusy("start"); setError("");
    try {
      await beforeStart?.();
      const body = bodyFromForm();
      remember({ started: await start(body), body });
      setWait(RESEND_WAIT); setResent(false); setOtp(""); setPassword("");
    } catch (err) {
      setError(problemMessage(err));
    } finally {
      setBusy("");
    }
  }

  async function resend() {
    if (!saved) return;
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
    remember(null); setError(""); setResent(false);
  }

  async function verify(e: React.FormEvent) {
    e.preventDefault();
    if (!saved) return;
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
        remember({ ...saved, started: { ...saved.started, status: result.status, message: result.message } });
      }
    } catch (err) {
      setError(problemMessage(err));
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
  const finish = willPublish ? "Publish my website" : "Claim my website";

  // --- Step 1: who you are and how to reach you -----------------------------------------------------
  if (!saved) {
    return (
      <Card key="form" className="gw-enter">
        <form onSubmit={submit} className="grid gap-5">
          <div>
            <h2 className="font-display text-2xl font-bold tracking-[-0.015em]">Claim your website</h2>
            <p className="mt-1 text-sm text-stone-600">Step 1 of 2: tell us who you are</p>
          </div>
          <FieldBlock label="Your name">
            {({ id }) => <input id={id} className={input} required minLength={2} autoComplete="name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />}
          </FieldBlock>

          <fieldset className="grid gap-2">
            <legend className="mb-2 text-sm font-medium">How should we confirm it&apos;s you?</legend>
            {methods.map((value) => (
              <label key={value} className={cx("flex min-h-14 cursor-pointer items-center gap-3 rounded-xl border px-3.5 py-2.5 transition-colors",
                method === value ? "border-brand-600 bg-brand-50" : "border-stone-300 bg-white hover:border-stone-400")}>
                <input type="radio" name="method" value={value} checked={method === value} onChange={() => { setMethod(value); setError(""); }} className="size-5 shrink-0 accent-brand-600" />
                <span>
                  <span className="block font-medium">{methodLabel[value].title}</span>
                  <span className="block text-sm text-stone-600">{methodLabel[value].detail}</span>
                </span>
              </label>
            ))}
          </fieldset>

          {method === "sms" ? (
            <FieldBlock label="Your mobile number"
              hint={last4 ? `Use the number ending ${last4} and your site is yours as soon as you enter the code. Another number works too; we check it first.` : "We text a 6-digit code to this number."}>
              {({ id, describedBy }) => <input id={id} aria-describedby={describedBy} className={input} type="tel" inputMode="tel" required autoComplete="tel" placeholder="0917 123 4567" value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} />}
            </FieldBlock>
          ) : (
            <FieldBlock label="Your email"
              hint={maskedEmail ? `Use ${maskedEmail} and your site is yours as soon as you open the link. Another address works too; we check it first.` : "We send a link to this address."}>
              {({ id, describedBy }) => <input id={id} aria-describedby={describedBy} className={input} type="email" required autoComplete="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />}
            </FieldBlock>
          )}
          {method === "business_identity" && (
            <FieldBlock label="DTI or SEC registration number" hint="As printed on your certificate. We use it only to confirm the business is yours.">
              {({ id, describedBy }) => <input id={id} aria-describedby={describedBy} className={input} required value={form.registration} onChange={(e) => setForm({ ...form, registration: e.target.value })} />}
            </FieldBlock>
          )}

          {note}
          {error && <Alert>{error}</Alert>}
          <button type="submit" className={action} disabled={busy === "start"} aria-busy={busy === "start"}>
            {busy === "start" ? (method === "sms" ? "Sending your code…" : "Sending your link…") : "Continue"}
          </button>
          <p className="text-sm leading-relaxed text-stone-600">
            Claiming is free. We use your number or email only to confirm it&apos;s you and to sign you in.
          </p>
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
            <h2 className="font-display text-2xl font-bold tracking-[-0.015em]">Enter your code</h2>
            <p className="mt-1 text-sm text-stone-600">Step 2 of 2: confirm it&apos;s you</p>
          </div>
          <p className="text-base leading-relaxed text-stone-700">
            We sent a 6-digit code to the number ending <strong className="font-semibold tabular-nums">{started.sent_to}</strong>.
            It can take a minute to arrive.
          </p>
          {resent && !error && <Alert tone="green">A new code is on its way. The earlier one no longer works.</Alert>}
          <FieldBlock label="6-digit code" error={error || undefined}>
            {({ id, describedBy }) => <input id={id} aria-describedby={describedBy} aria-invalid={!!error} className={cx(input, "text-center font-mono text-2xl tracking-[0.3em]")} inputMode="numeric" autoComplete="one-time-code" pattern="\d{6}" maxLength={6} required value={otp} onChange={(e) => { setOtp(e.target.value.replace(/\D/g, "")); setError(""); }} />}
          </FieldBlock>
          {started.needs_password && (
            <FieldBlock label="Choose a password" hint={`At least 10 characters. You sign in with your mobile number and this password.`}>
              {({ id, describedBy }) => (
                <div className="relative">
                  <input id={id} aria-describedby={describedBy} className={cx(input, "pr-20")} type={showPassword ? "text" : "password"} required minLength={10} autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} />
                  <button type="button" onClick={() => setShowPassword(!showPassword)} aria-pressed={showPassword}
                    className="gw-press absolute inset-y-0 right-1 my-0.5 inline-flex min-w-16 items-center justify-center rounded-lg px-3 text-sm font-medium text-brand-700 hover:bg-brand-50">
                    {showPassword ? "Hide" : "Show"}
                  </button>
                </div>
              )}
            </FieldBlock>
          )}
          <button type="submit" className={action} disabled={busy === "verify"} aria-busy={busy === "verify"}>
            {busy === "verify" ? "Checking your code…" : finish}
          </button>
          {willPublish && <p className="text-sm text-stone-600">Your website goes online when you tap the button. You can change anything afterwards.</p>}
          <div className="flex flex-wrap gap-x-4 border-t border-line pt-3">
            <button type="button" className={quiet} onClick={resend} disabled={wait > 0 || busy === "resend"}>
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
            <h2 className="font-display text-2xl font-bold tracking-[-0.015em]">Check your email</h2>
            <p className="mt-1 text-sm text-stone-600">Step 2 of 2: confirm it&apos;s you</p>
          </div>
          <p className="text-base leading-relaxed text-stone-700">
            We sent a link to <strong className="break-all font-semibold">{body.claimant_email}</strong>. Open it to
            {willPublish ? " publish your website" : " finish claiming your website"}. The link works for 48 hours.
          </p>
          {body.method === "business_identity" && (
            <p className="text-sm leading-relaxed text-stone-600">After you open it, our team checks your registration before handing the site over. We will email you when that is done.</p>
          )}
          <p className="text-sm leading-relaxed text-stone-600">Nothing after a few minutes? Look in your spam or promotions folder.</p>
          {resent && !error && <Alert tone="green">We sent the link again. Use the newest email; the earlier link no longer works.</Alert>}
          {error && <Alert>{error}</Alert>}
          <div className="flex flex-wrap gap-x-4 border-t border-line pt-3">
            <button type="button" className={quiet} onClick={resend} disabled={wait > 0 || busy === "resend"}>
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
      <div className="grid gap-3">
        <h2 className="font-display text-2xl font-bold tracking-[-0.015em]">Thank you. We&apos;re checking your claim.</h2>
        <p className="text-base leading-relaxed text-stone-700">{started.message}</p>
        <p className="text-sm text-stone-600">You don&apos;t need to do anything else for now.</p>
      </div>
    </Card>
  );
}

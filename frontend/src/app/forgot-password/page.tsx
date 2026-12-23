"use client";

import Link from "next/link";
import { useState } from "react";
import { BrandLogo } from "@/components/logo";
import { StepHeading } from "@/components/step-heading";
import { Alert, Button, Field, Input } from "@/components/ui";
import { api, problemMessage } from "@/lib/api";

export default function ForgotPasswordPage() {
  const [who, setWho] = useState("");
  const [sentTo, setSentTo] = useState("");
  const [moved, setMoved] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      await api("/auth/forgot-password", { auth: false, timeoutMs: 15_000, body: { email: who.trim() } });
      setMoved(true);
      setSentTo(who.trim());
    } catch (err) {
      setError(problemMessage(err));
    } finally {
      setBusy(false);
    }
  }

  const byEmail = sentTo.includes("@");
  return (
    <div className="theme-gn grid min-h-dvh place-items-center px-5 py-10">
      <main className="w-full max-w-sm">
        <BrandLogo />
        {sentTo ? (
          <div className="mt-8">
            <StepHeading as="h1" focus title={byEmail ? "Check your email" : "Check your texts"} className="text-2xl tracking-tight">
              {byEmail ? "Check your email" : "Check your texts"}
            </StepHeading>
            {/* Never confirms that the account exists: this page is open to anyone. */}
            <p className="mt-3 text-base leading-relaxed text-stone-700">
              If <strong className="font-semibold [overflow-wrap:anywhere]">{sentTo}</strong> has an account, we just sent a
              link to choose a new password. It works for one hour.
            </p>
            <p className="mt-3 text-sm leading-relaxed text-stone-600">
              Nothing after a few minutes? {byEmail && "Look in your spam folder. "}Make sure it&apos;s the
              {byEmail ? " email" : " number"} you claimed your website with.
            </p>
            <Button variant="secondary" className="mt-5" onClick={() => { setMoved(true); setSentTo(""); }}>Try another email or number</Button>
          </div>
        ) : (
          <>
            <StepHeading as="h1" focus={moved} className="mt-8 text-2xl tracking-tight">Forgot your password?</StepHeading>
            <p className="mt-1 text-sm leading-relaxed text-stone-600">We&apos;ll send you a link to choose a new one.</p>
            <form onSubmit={onSubmit} className="mt-6 grid gap-4">
              <Field label="Email or mobile number" hint="Use the one you claimed your website with.">
                <Input type="text" inputMode="email" autoComplete="username" autoCapitalize="none" required minLength={3} value={who} onChange={(e) => setWho(e.target.value)} />
              </Field>
              <Alert>{error}</Alert>
              <Button type="submit" busy={busy}>Send me a link</Button>
            </form>
          </>
        )}
        <p className="mt-6 text-sm">
          <Link href="/login" className="inline-flex min-h-11 items-center font-medium text-brand-700 underline underline-offset-2">Back to sign in</Link>
        </p>
      </main>
    </div>
  );
}

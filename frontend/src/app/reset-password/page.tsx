"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { BrandLogo } from "@/components/logo";
import { StepHeading } from "@/components/step-heading";
import { Alert, Button, Field, Input } from "@/components/ui";
import { ApiError, api, problemMessage, tokens } from "@/lib/api";
import type { TokenPair, User } from "@/lib/types";

function ResetForm() {
  const token = useSearchParams().get("token");
  const router = useRouter();
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);
  const [expired, setExpired] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      tokens.set(await api<TokenPair>("/auth/reset-password", { auth: false, timeoutMs: 15_000, body: { token, new_password: password } }));
      const user = await api<User>("/auth/me");
      router.replace(user.role === "customer" ? "/portal" : "/admin");
    } catch (err) {
      if (err instanceof ApiError && err.code === "reset_link_invalid") setExpired(true);
      else setError(problemMessage(err));
      setBusy(false);
    }
  }

  if (!token || expired) {
    return (
      <div className="mt-8">
        <StepHeading as="h1" focus={expired} title="This link doesn't work any more" className="text-2xl tracking-tight">This link doesn&apos;t work any more</StepHeading>
        <p className="mt-3 text-base leading-relaxed text-stone-700">Each link works once, for one hour. Ask for a new one and use the newest message.</p>
        <Link href="/forgot-password" className="mt-3 inline-flex min-h-11 items-center font-medium text-brand-700 underline underline-offset-2">Send me a new link</Link>
      </div>
    );
  }
  return (
    <>
      <StepHeading as="h1" className="mt-8 text-2xl tracking-tight">Choose a new password</StepHeading>
      <p className="mt-1 text-sm leading-relaxed text-stone-600">Any other device signed in to your account will be signed out.</p>
      <form onSubmit={onSubmit} className="mt-6 grid gap-4">
        <Field label="New password" hint="At least 10 characters.">
          <Input type={show ? "text" : "password"} autoComplete="new-password" required minLength={10} maxLength={200} value={password} onChange={(e) => setPassword(e.target.value)} />
        </Field>
        <label className="flex min-h-11 cursor-pointer items-center gap-2.5 text-sm">
          <input type="checkbox" checked={show} onChange={(e) => setShow(e.target.checked)} className="size-5 accent-brand-600" /> Show password
        </label>
        <Alert>{error}</Alert>
        <Button type="submit" busy={busy}>Save and sign in</Button>
      </form>
    </>
  );
}

export default function ResetPasswordPage() {
  return (
    <div className="theme-gn grid min-h-dvh place-items-center px-5 py-10">
      <main className="w-full max-w-sm">
        <BrandLogo />
        <Suspense><ResetForm /></Suspense>
      </main>
    </div>
  );
}

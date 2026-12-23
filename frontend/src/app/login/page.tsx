"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { BrandLogo } from "@/components/logo";
import { Alert, Button, Field, Input } from "@/components/ui";
import { login, problemMessage } from "@/lib/api";
import { BRAND } from "@/lib/brand";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const user = await login(email, password);
      router.replace(user.role === "customer" ? "/portal" : "/admin");
    } catch (err) {
      setError(problemMessage(err));
      setBusy(false);
    }
  }

  return (
    <div className="theme-gn grid min-h-dvh place-items-center px-5">
      <div className="w-full max-w-sm">
        <BrandLogo />
        <h1 className="mt-8 text-2xl font-semibold tracking-tight">Sign in</h1>
        <p className="mt-1 text-sm text-stone-600">Manage your website.</p>
        <form onSubmit={onSubmit} className="mt-6 grid gap-4">
          <Field label="Email or mobile number" hint="Use the one you claimed your website with.">
            <Input type="text" inputMode="email" autoComplete="username" autoCapitalize="none" required value={email} onChange={(e) => setEmail(e.target.value)} />
          </Field>
          <Field label="Password">
            <Input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
          </Field>
          <Alert>{error}</Alert>
          <Button type="submit" busy={busy}>Sign in</Button>
        </form>
        <Link href="/forgot-password" className="mt-3 inline-flex min-h-11 items-center text-sm font-medium text-brand-700 underline underline-offset-2">Forgot your password?</Link>
        <p className="mt-3 text-sm text-stone-600">
          New to {BRAND}?{" "}
          <Link href="/get-started" className="font-medium text-brand-700 underline underline-offset-2">Get your free website</Link>
        </p>
      </div>
    </div>
  );
}

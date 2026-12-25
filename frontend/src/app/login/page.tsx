"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { SignInShell } from "@/components/sign-in-shell";
import { Alert, Button, Field, Input, PasswordField } from "@/components/ui";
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
    <SignInShell>
        <h1 className="mt-10 font-display text-4xl font-semibold tracking-[-0.03em] text-ube-900">Sign in</h1>
        <p className="mt-3 text-lg text-stone-700">Manage your website.</p>
        <form onSubmit={onSubmit} className="mt-6 grid gap-4">
          <Field label="Email or mobile number" hint="Use the one you claimed your website with.">
            <Input type="text" inputMode="email" autoComplete="username" autoCapitalize="none" required value={email} onChange={(e) => setEmail(e.target.value)} />
          </Field>
          <PasswordField label="Password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
          <Alert>{error}</Alert>
          <Button type="submit" busy={busy}>Sign in</Button>
        </form>
        <Link href="/forgot-password" className="mt-3 inline-flex min-h-11 items-center text-sm font-medium text-ube-700 underline underline-offset-2">Forgot your password?</Link>
        <p className="mt-3 text-sm text-stone-600">
          New to {BRAND}?{" "}
          <Link href="/get-started" className="font-medium text-ube-700 underline underline-offset-2">Get your free website</Link>
        </p>
    </SignInShell>
  );
}

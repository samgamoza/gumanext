"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { BrandLogo } from "@/components/logo";
import { Alert, Button, Field, Input } from "@/components/ui";
import { api, login, problemMessage, tokens } from "@/lib/api";
import { BRAND } from "@/lib/brand";
import type { User } from "@/lib/types";

const STAFF = new Set(["admin", "operator", "readonly"]);

/** Where to go after signing in: the console page that sent the person here, never anywhere else. */
function returnPath(next: string | null): string {
  return next && /^\/admin(\/[\w\-/]*)?$/.test(next) && !next.startsWith("/admin/login") ? next : "/admin";
}

function StaffSignIn() {
  const router = useRouter();
  const next = returnPath(useSearchParams().get("next"));
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [ownerAccount, setOwnerAccount] = useState(false);
  const [busy, setBusy] = useState(false);

  // Already signed in as staff: straight to the console.
  useEffect(() => {
    if (!tokens.access) return;
    api<User>("/auth/me").then((me) => { if (STAFF.has(me.role)) router.replace(next); }).catch(() => {});
  }, [router, next]);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    setOwnerAccount(false);
    try {
      const user = await login(email, password);
      if (!STAFF.has(user.role)) {
        // A business owner's account: don't keep them signed in here; send them to their own sign-in.
        tokens.clear();
        setOwnerAccount(true);
        setBusy(false);
        return;
      }
      router.replace(next);
    } catch (err) {
      setError(problemMessage(err));
      setBusy(false);
    }
  }

  return (
    <div className="theme-gn grid min-h-dvh place-items-center bg-stone-50 px-5 py-10">
      <div className="w-full max-w-sm">
        <BrandLogo href="/" />
        <div className="mt-8 rounded-xl border border-line bg-white p-6 shadow-sm">
          <p className="text-xs font-semibold uppercase tracking-wider text-brand-700">Staff console</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight">Staff sign-in</h1>
          <p className="mt-1 text-sm text-stone-600">For the {BRAND} team. Your activity here is recorded in the activity log.</p>
          <form onSubmit={onSubmit} className="mt-6 grid gap-4">
            <Field label="Work email">
              <Input type="email" autoComplete="username" autoCapitalize="none" spellCheck={false} required autoFocus
                value={email} onChange={(e) => setEmail(e.target.value)} />
            </Field>
            <Field label="Password">
              <Input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
            </Field>
            <Alert>{error}</Alert>
            {ownerAccount && (
              <div role="alert" className="rounded-lg border border-line bg-stone-50 px-3.5 py-3 text-sm text-stone-700">
                That&apos;s a business owner&apos;s account, which can&apos;t open the staff console.{" "}
                <Link href="/login" className="font-medium text-brand-700 underline underline-offset-2">Sign in to manage your website</Link>
              </div>
            )}
            <Button type="submit" busy={busy}>Sign in to the console</Button>
          </form>
        </div>
        <p className="mt-6 text-sm text-stone-600">
          Own a business on {BRAND}?{" "}
          <Link href="/login" className="font-medium text-brand-700 underline underline-offset-2">Sign in here</Link>
        </p>
      </div>
    </div>
  );
}

export default function StaffSignInPage() {
  return <Suspense><StaffSignIn /></Suspense>;
}

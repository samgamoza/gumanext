"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";
import { BrandLogo } from "@/components/logo";
import { Bone, LoadProblem, Loading } from "@/components/public-states";
import { StepHeading } from "@/components/step-heading";
import { Alert, Button, Field, Input } from "@/components/ui";
import { ApiError, api, problemMessage, tokens } from "@/lib/api";
import type { TokenPair } from "@/lib/types";

interface Invitation { business_name: string; name: string; email: string; has_account: boolean }

const GONE = "The invitation may have expired, or was already used. If you've set up your login, just sign in. Otherwise ask the business for a new invitation.";

function JoinForm() {
  const token = useSearchParams().get("token");
  const router = useRouter();
  const [invitation, setInvitation] = useState<Invitation | null>(null);
  const [problem, setProblem] = useState<{ title: string; message: string; retry: boolean } | null>(null);
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    setProblem(null);
    if (!token) { setProblem({ title: "This link doesn't work any more", message: GONE, retry: false }); return; }
    api<Invitation>("/auth/invitations/lookup", { auth: false, timeoutMs: 15_000, body: { token } }).then(setInvitation)
      .catch((e) => setProblem(e instanceof ApiError && e.status === 422
        ? { title: "This link doesn't work any more", message: GONE, retry: false }
        : { title: "We couldn't open your invitation", message: problemMessage(e), retry: true }));
  }, [token]);
  useEffect(load, [load]);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      tokens.set(await api<TokenPair>("/auth/invitations/accept", { auth: false, timeoutMs: 15_000, body: { token, password } }));
      router.replace("/portal");
    } catch (err) {
      setError(problemMessage(err));
      setBusy(false);
    }
  }

  if (problem) return <div className="mt-8"><LoadProblem title={problem.title} message={problem.message} onRetry={problem.retry ? load : undefined} /></div>;
  if (!invitation) return <div className="mt-8"><Loading label="Opening your invitation…"><Bone className="h-56 w-full rounded-xl" /></Loading></div>;
  return (
    <>
      <StepHeading as="h1" className="mt-8 text-2xl tracking-tight">Help {invitation.business_name} answer customers</StepHeading>
      <p className="mt-2 text-base leading-relaxed text-stone-700">
        Hi {invitation.name}. {invitation.has_account ? "You already have an account for this email. Enter its password to join." : "Choose a password to set up your login."}
      </p>
      <form onSubmit={onSubmit} className="mt-6 grid gap-4">
        <Field label="Email"><Input type="email" autoComplete="username" readOnly value={invitation.email} /></Field>
        <Field label="Password" hint={invitation.has_account ? undefined : "At least 10 characters."}>
          <Input type={show ? "text" : "password"} required maxLength={200} minLength={invitation.has_account ? 1 : 10}
            autoComplete={invitation.has_account ? "current-password" : "new-password"} value={password} onChange={(e) => setPassword(e.target.value)} />
        </Field>
        <label className="flex min-h-11 cursor-pointer items-center gap-2.5 text-sm">
          <input type="checkbox" checked={show} onChange={(e) => setShow(e.target.checked)} className="size-5 accent-brand-600" /> Show password
        </label>
        {error && <Alert>{error}</Alert>}
        <Button type="submit" busy={busy}>Join and sign in</Button>
      </form>
    </>
  );
}

export default function JoinPage() {
  return (
    <div className="theme-gn grid min-h-dvh place-items-center px-5 py-10">
      <main className="w-full max-w-sm">
        <BrandLogo />
        <Suspense><JoinForm /></Suspense>
      </main>
    </div>
  );
}

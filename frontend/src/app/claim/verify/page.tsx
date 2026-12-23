"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { ClaimInReview } from "@/components/claim-review";
import { display } from "@/components/landing-font";
import { BrandLogo } from "@/components/logo";
import { Bone, Loading } from "@/components/public-states";
import { Alert, Card, cx } from "@/components/ui";
import { ApiError, api, problemMessage, tokens } from "@/lib/api";
import type { TokenPair } from "@/lib/types";
import { BRAND } from "@/lib/brand";

// Where the emailed link lands. Before asking for anything it says which business this is and what tapping the
// button will do: on a private draft, that tap puts the website online.

interface Info {
  business_name: string; address: string; claimant_name: string;
  needs_password: boolean; will_publish: boolean; needs_review: boolean;
}

const action = "inline-flex min-h-12 w-full items-center justify-center rounded-xl bg-mango-400 px-5 text-base font-semibold text-night-950 gw-press hover:bg-mango-300 disabled:opacity-60";
const link = "inline-flex min-h-11 items-center font-medium text-brand-700 underline underline-offset-2";

function LinkProblem({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <Card>
      <h1 className="font-display text-2xl font-bold tracking-[-0.015em]">{title}</h1>
      <div className="mt-2 grid gap-3 text-base leading-relaxed text-stone-700">{children}</div>
    </Card>
  );
}

function VerifyForm() {
  const token = useSearchParams().get("token");
  const router = useRouter();
  const [info, setInfo] = useState<Info | null>(null);
  const [problem, setProblem] = useState<"" | "used" | "other">("");
  const [problemText, setProblemText] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!token) return;
    api<Info>(`/claims/verify-info?token=${encodeURIComponent(token)}`, { auth: false, timeoutMs: 15_000 })
      .then(setInfo)
      .catch((err) => {
        if (err instanceof ApiError && err.status === 404) setProblem("used");
        else { setProblem("other"); setProblemText(problemMessage(err)); }
      });
  }, [token]);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const result = await api<{ status: string; message: string; tokens: TokenPair | null }>("/claims/verify", {
        auth: false, timeoutMs: 15_000, body: { token, password: password || null },
      });
      if (result.tokens) {
        tokens.set(result.tokens);
        router.replace("/portal");
        return;
      }
      setDone(result.message);
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) setProblem("used");
      else setError(problemMessage(err));
    } finally {
      setBusy(false);
    }
  }

  if (!token) {
    return (
      <LinkProblem title="This link is incomplete">
        <p>Open it again from the email we sent you, or copy the whole link into your browser.</p>
        <p><Link href="/#find" className={link}>Find my website and start again</Link></p>
      </LinkProblem>
    );
  }
  if (problem === "used") {
    return (
      <LinkProblem title="This link has already been used">
        <p>Each link works once. If you have already claimed your website, sign in to manage it.</p>
        <p className="flex flex-wrap gap-x-5 gap-y-2">
          <Link href="/login" className={link}>Sign in</Link>
          <Link href="/#find" className={link}>Find my website and start again</Link>
        </p>
      </LinkProblem>
    );
  }
  if (problem === "other") {
    return (
      <LinkProblem title="We couldn't open this link">
        <p>{problemText}</p>
        <p><button type="button" className={link} onClick={() => window.location.reload()}>Try again</button></p>
      </LinkProblem>
    );
  }
  if (done) {
    return (
      <Card className="gw-enter">
        <div role="status"><ClaimInReview heading="h1" message={done} willPublish={!!info?.will_publish} /></div>
      </Card>
    );
  }
  if (!info) {
    return (
      <Loading label="Checking your link…">
        <div className="grid gap-3"><Bone className="h-9 w-4/5" /><Bone className="h-5 w-2/3" /><Bone className="mt-3 h-40 w-full rounded-xl" /></div>
      </Loading>
    );
  }

  const button = info.needs_review ? "Confirm my claim" : info.will_publish ? "Publish my website" : "Claim my website";
  return (
    <Card className="gw-enter">
      <form onSubmit={onSubmit} className="grid gap-5">
        <div>
          <h1 className="font-display text-3xl font-bold leading-tight tracking-[-0.02em] text-balance">
            {info.will_publish && !info.needs_review ? `Ready to put ${info.business_name} online?` : `Confirm your claim for ${info.business_name}`}
          </h1>
          <p className="mt-3 text-base leading-relaxed text-stone-700">
            {info.needs_review
              ? <>Tap the button to confirm it&apos;s you. A person on our team then checks your claim. {info.will_publish && "Nothing goes online until it is approved. "}We&apos;ll email you when it is.</>
              : info.will_publish
                ? <>Tapping the button puts your website online at <strong className="font-semibold [overflow-wrap:anywhere]">{info.address}</strong> and makes it yours to manage. You can change anything afterwards.</>
                : <>Tapping the button makes the website at <strong className="font-semibold [overflow-wrap:anywhere]">{info.address}</strong> yours to manage.</>}
          </p>
        </div>
        {info.needs_password ? (
          <div className="grid gap-1.5">
            <label htmlFor="new-password" className="text-sm font-medium">Choose a password</label>
            <div className="relative">
              <input id="new-password" aria-describedby="new-password-hint" type={showPassword ? "text" : "password"} required minLength={10} autoComplete="new-password"
                value={password} onChange={(e) => setPassword(e.target.value)}
                className="h-12 w-full rounded-xl border border-stone-400 bg-white px-3.5 pr-20 text-base text-ink" />
              <button type="button" onClick={() => setShowPassword(!showPassword)} aria-pressed={showPassword}
                className="gw-press absolute inset-y-0 right-1 my-0.5 inline-flex min-w-16 items-center justify-center rounded-lg px-3 text-sm font-medium text-brand-700 hover:bg-brand-50">
                {showPassword ? "Hide" : "Show"}
              </button>
            </div>
            <p id="new-password-hint" className="text-sm text-stone-600">At least 10 characters. You use it with your email to sign in and manage your website.</p>
          </div>
        ) : (
          <p className="text-sm leading-relaxed text-stone-600">You already have a {BRAND} account with this email, so there is no new password to set.</p>
        )}
        {error && <Alert>{error}</Alert>}
        <button type="submit" className={action} disabled={busy} aria-busy={busy}>{busy ? "One moment…" : button}</button>
        <p className="text-sm text-stone-600">Not you, or changed your mind? Close this page and nothing happens.</p>
      </form>
    </Card>
  );
}

export default function VerifyPage() {
  return (
    <div className={cx(display.variable, "theme-gn theme-claim mx-auto max-w-md px-5 py-10")}>
      <BrandLogo />
      <main className="mt-10">
        <Suspense>
          <VerifyForm />
        </Suspense>
      </main>
    </div>
  );
}

"use client";

import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { preload } from "react-dom";
import { ClaimForm, type ClaimStarted } from "@/components/claim-form";
import { WhyThisSite } from "@/components/claim-trust";
import { PrivateLink } from "@/components/private-link";
import { display } from "@/components/landing-font";
import { BrandLogo } from "@/components/logo";
import { Bone, LoadProblem, Loading } from "@/components/public-states";
import { Alert, cx } from "@/components/ui";
import { API_URL, ApiError, api, problemMessage } from "@/lib/api";
import type { PublicSiteInfo } from "@/lib/types";
import { BRAND, SITE_DOMAIN } from "@/lib/brand";

function ClaimFlow() {
  const { subdomain } = useParams<{ subdomain: string }>();
  const search = useSearchParams();
  preload(`${API_URL}/api/v1/public/sites/${subdomain}`, { as: "fetch", crossOrigin: "anonymous" });  // while the scripts arrive
  const [site, setSite] = useState<PublicSiteInfo | null>(null);
  const [loadError, setLoadError] = useState<{ title: string; message: string; retry: boolean } | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    setLoadError(null);
    api<PublicSiteInfo>(`/public/sites/${subdomain}`, { auth: false, timeoutMs: 15_000 })
      .then(setSite)
      .catch((err) => setLoadError(
        err instanceof ApiError && err.status === 404
          ? { title: "We couldn't find this website", message: `There's no ${BRAND} website at ${subdomain}.${SITE_DOMAIN}. Check the address in the text or email we sent you, or search again from the home page.`, retry: false }
          : { title: "We couldn't load this page", message: problemMessage(err), retry: true },
      ));
  }, [subdomain, attempt]);

  return (
    <div className={cx(display.variable, "theme-gn theme-claim mx-auto max-w-xl px-5 py-10")}>
      <BrandLogo />
      <main>
      {loadError && (
        <div className="mt-10">
          <LoadProblem title={loadError.title} message={loadError.message} onRetry={loadError.retry ? () => setAttempt((n) => n + 1) : undefined} />
          {!loadError.retry && (
            <div className="mt-4 flex flex-wrap gap-x-5 gap-y-2 text-sm font-medium">
              <a href="/get-started" className="inline-flex min-h-11 items-center text-brand-700 underline underline-offset-2">Ask us to make a website</a>
              <a href="/" className="inline-flex min-h-11 items-center text-brand-700 underline underline-offset-2">Back to the home page</a>
            </div>
          )}
        </div>
      )}
      {!site && !loadError && (
        <Loading label="Loading the website details…">
          <div className="mt-10 grid gap-3">
            <Bone className="h-9 w-3/4" />
            <Bone className="h-5 w-48" />
            <Bone className="mt-3 h-12 w-full rounded-xl" />
            <Bone className="mt-3 h-80 w-full rounded-xl" />
          </div>
        </Loading>
      )}
      {site && (
        <>
          <h1 className="mt-10 text-balance font-display text-3xl font-bold tracking-[-0.02em] sm:text-4xl">Claim {site.business_name}</h1>
          <p className="mt-2 text-stone-600">
            {[site.city, site.province].filter(Boolean).join(", ")}
            {site.url && (
              <> · <a className="inline-flex min-h-11 items-center font-medium text-brand-700 underline underline-offset-2" href={site.url} target="_blank" rel="noopener">See the website</a></>
            )}
          </p>

          {site.is_private ? (
            <div className="mt-8"><PrivateLink site={site} /></div>
          ) : site.is_claimed ? (
            <div className="mt-8 grid gap-3">
              <Alert tone="amber">This website has already been claimed by its owner.</Alert>
              <p className="text-base text-stone-700">Is it yours? <Link href="/login" className="py-3 font-medium text-brand-700 underline underline-offset-2">Sign in to manage it</Link>.</p>
            </div>
          ) : (
            <>
              <div className="mt-6"><WhyThisSite published subdomain={subdomain} /></div>
              <div className="mt-6">
                <ClaimForm
                  storageKey={`gw-claim:${subdomain}`}
                  methods={site.masked_phone ? ["sms", "email", "business_identity"] : ["email", "sms", "business_identity"]}
                  maskedEmail={site.masked_email}
                  maskedPhone={site.masked_phone}
                  willPublish={false}
                  start={(body) => api<ClaimStarted>("/claims", {
                    auth: false, timeoutMs: 15_000, body: { ...body, subdomain, evidence: body.evidence ?? {}, ref: search.get("ref") },
                  })}
                />
              </div>
            </>
          )}
        </>
      )}
      </main>
    </div>
  );
}

export default function ClaimPage() {
  return (
    <Suspense>
      <ClaimFlow />
    </Suspense>
  );
}

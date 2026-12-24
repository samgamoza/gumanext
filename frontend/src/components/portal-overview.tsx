"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { DailyColumns } from "@/components/daily-columns";
import { Badge, Button, Card, cx } from "@/components/ui";
import type { CustomerDashboard, Media } from "@/lib/types";

const DAY_MS = 86_400_000;

function fmtDate(iso: string) {
  return new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short" });
}

/** Copies the site address and says so, for people who can't see the button change. */
function useCopy(text: string | null | undefined, onCopied?: () => void) {
  const [copied, setCopied] = useState(false);
  async function copy() {
    if (!text) return;
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      onCopied?.();
      setTimeout(() => setCopied(false), 2500);
    } catch {
      window.prompt("Copy your website address:", text);
      onCopied?.();
    }
  }
  return { copied, copy };
}

/** The nameplate at the top of the frame, set in the shell panes. */
export function ShopHeader({ dashboard }: { dashboard: CustomerDashboard }) {
  const site = dashboard.website;
  const { copied, copy } = useCopy(site?.url);
  return (
    <div className="capiz border-b-[6px] border-ube-900 p-3 sm:p-5">
      <div className="flex flex-wrap items-center justify-between gap-x-8 gap-y-4 rounded-md bg-white px-4 py-4 sm:px-6 sm:py-5">
        <div className="min-w-0">
          <h1 className="font-display text-2xl font-semibold leading-tight text-ube-900 sm:text-[2rem]">{dashboard.business.name}</h1>
          {site && <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1"><Badge>{site.status}</Badge>{site.url && <span className="break-all text-stone-600">{site.url.replace(/^https?:\/\//, "").replace(/\/$/, "")}</span>}</div>}
        </div>
        {site?.url && (
          <div className="flex flex-wrap gap-2">
            <Button variant="secondary" onClick={copy}>{copied ? "Link copied" : "Copy link"}</Button>
            <a href={site.url} target="_blank" rel="noopener" className="gw-press inline-flex h-11 items-center rounded-md bg-ube-700 px-5 text-[0.9375rem] font-semibold text-white hover:bg-ube-800">Visit website</a>
          </div>
        )}
      </div>
    </div>
  );
}

function CheckIcon({ done }: { done: boolean }) {
  return done ? (
    <svg viewBox="0 0 20 20" aria-hidden="true" className="size-5 shrink-0 text-white">
      <circle cx="10" cy="10" r="9" className="fill-ube-700 stroke-ube-700" strokeWidth="1.5" />
      <path d="m6.5 10.2 2.3 2.3 4.7-5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  ) : (
    <svg viewBox="0 0 20 20" aria-hidden="true" className="size-5 shrink-0 text-stone-500">
      <circle cx="10" cy="10" r="9" fill="none" stroke="currentColor" strokeWidth="1.5" strokeDasharray="3 3" />
    </svg>
  );
}

/**
 * First steps after claiming. Each step is worked out from real data (a photo uploaded, contact details filled in),
 * except sharing, which only this browser can know about. Hidden once everything is done, or when dismissed.
 */
export function FirstSteps({ dashboard, media }: { dashboard: CustomerDashboard; media: Media[] }) {
  const websiteId = dashboard.website?.id ?? "none";
  const sharedKey = `gw-shared-${websiteId}`;
  const hiddenKey = `gw-first-steps-hidden-${websiteId}`;
  const [shared, setShared] = useState(false);
  const [hidden, setHidden] = useState(true); // until localStorage is read, to avoid a flash
  useEffect(() => {
    setShared(localStorage.getItem(sharedKey) === "1");
    setHidden(localStorage.getItem(hiddenKey) === "1");
  }, [sharedKey, hiddenKey]);
  const markShared = () => { localStorage.setItem(sharedKey, "1"); setShared(true); };
  const { copied, copy } = useCopy(dashboard.website?.url, markShared);

  const live = dashboard.website?.status === "published";
  const b = dashboard.business;
  const steps = [
    { done: live, title: live ? "Your website is live" : "Your website is being published",
      body: live ? "You claimed it, and anyone can find it now." : "This usually takes a moment. Refresh to check." },
    { done: media.length > 0, title: "Add a photo of your business",
      body: "Real photos of your shop, food or work make people trust you.", href: "/portal/website#photos", action: "Add photos" },
    { done: Boolean(b.phone && b.address), title: "Check your phone number and address",
      body: "So customers can call you and find you.", href: "/portal/website#profile", action: "Check details" },
    { done: shared, title: "Share your website",
      body: "Post the link on your Facebook page and send it to regular customers." },
  ];
  const doneCount = steps.filter((s) => s.done).length;
  if (hidden || doneCount === steps.length) return null;

  return (
    <section aria-labelledby="first-steps" className="rounded-lg bg-white">
      <header className="flex items-start justify-between gap-3 px-5 pb-2 pt-5 sm:px-6">
        <div className="min-w-0">
          <h2 id="first-steps" className="font-display text-lg font-semibold">Get your website ready for customers</h2>
          <div className="mt-2 flex items-center gap-3">
            {/* A single ratio against its limit: a meter, same hue for track and fill. */}
            <div role="meter" aria-valuemin={0} aria-valuemax={steps.length} aria-valuenow={doneCount}
              aria-label="First steps done" className="h-1.5 w-32 overflow-hidden rounded-full bg-ube-100">
              <div className="h-full rounded-full bg-ube-700" style={{ width: `${(doneCount / steps.length) * 100}%` }} />
            </div>
            <span className="text-sm tabular-nums text-stone-600">{doneCount} of {steps.length} done</span>
          </div>
        </div>
        <button onClick={() => { localStorage.setItem(hiddenKey, "1"); setHidden(true); }}
          className="-mr-2 -mt-1.5 inline-flex shrink-0 min-h-10 items-center rounded-lg px-2 text-sm font-medium text-stone-600 hover:bg-stone-100 hover:text-ink max-sm:min-h-11">
          Hide
        </button>
      </header>
      <ol className="divide-y divide-line">
        {steps.map((s, i) => (
          <li key={s.title} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-5 py-4 sm:px-6">
            <CheckIcon done={s.done} />
            <div className="min-w-0 flex-1">
              <div className={cx("font-semibold", s.done && "text-stone-600")}>
                <span className="sr-only">{s.done ? "Done: " : "To do: "}</span>{s.title}
              </div>
              {!s.done && <div className="text-stone-600">{s.body}</div>}
            </div>
            {!s.done && s.href && (
              <Link href={s.href} className="inline-flex h-9 items-center rounded-md border border-ube-200 px-4 text-sm font-semibold text-ube-800 hover:bg-ube-50 max-sm:h-11">
                {s.action}
              </Link>
            )}
            {!s.done && i === 3 && dashboard.website?.url && (
              <Button size="sm" onClick={copy}>{copied ? "Link copied" : "Copy link"}</Button>
            )}
          </li>
        ))}
      </ol>
      <span aria-live="polite" className="sr-only">{copied ? "Website link copied" : ""}</span>
    </section>
  );
}

/** A young site is measured from the day it went live, never padded with days it didn't exist. */
function useReach(dashboard: CustomerDashboard) {
  const { stats, website } = dashboard;
  const since = website?.published_at && Date.now() - new Date(website.published_at).getTime() < 29 * DAY_MS ? website.published_at : null;
  const series = (stats.page_views_daily ?? []).filter((d) => !since || d.day >= since.slice(0, 10)).map((d) => ({ day: d.day, value: d.count }));
  return { stats, website, series, period: since ? `Since ${fmtDate(since)}` : "Last 30 days" };
}

/** Three headline numbers, read as one short list. */
export function Numbers({ dashboard }: { dashboard: CustomerDashboard }) {
  const { stats, period } = useReach(dashboard);
  return (
    <Card title="How people find you" actions={<span className="text-sm text-stone-600">{period}</span>}>
      <dl className="grid gap-3 max-lg:grid-cols-3">
        {[["Visits", stats.page_views_30d], ["Call taps", stats.phone_clicks_30d], ["Inquiries", stats.leads_30d]].map(([label, value]) => (
          <div key={label} className="flex justify-between gap-1 max-lg:flex-col-reverse lg:items-baseline">
            <dt className="text-stone-700">{label}</dt>
            <dd className="font-display text-3xl font-semibold tabular-nums text-ube-900">{value}</dd>
          </div>
        ))}
      </dl>
    </Card>
  );
}

/** Visits per day; with none yet it says so instead of drawing an empty axis. */
export function Visits({ dashboard }: { dashboard: CustomerDashboard }) {
  const { stats, website, series } = useReach(dashboard);
  const { copied, copy } = useCopy(website?.url);
  const live = website?.status === "published";
  const noVisits = stats.page_views_30d === 0;
  return (
      <Card title="Visits per day">
        {!live ? (
          <p className="py-6 text-center text-sm text-stone-600">Visits will show here once your website is live.</p>
        ) : noVisits || series.length < 2 ? (
          <div className="grid justify-items-center gap-3 py-6 text-center">
            <p className="max-w-md text-sm text-stone-600">
              {noVisits ? "No visits yet. " : "Your first visits are in. "}
              A day-by-day chart appears here once your website has been live for a couple of days.
              {noVisits && " Sharing your link is the quickest way to get your first visitors."}
            </p>
            {noVisits && website?.url && <Button size="sm" variant="secondary" onClick={copy}>{copied ? "Link copied" : "Copy your website link"}</Button>}
            <span aria-live="polite" className="sr-only">{copied ? "Website link copied" : ""}</span>
          </div>
        ) : (
          <DailyColumns data={series} label="Visits" />
        )}
      </Card>
  );
}

"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { DailyColumns } from "@/components/daily-columns";
import { Button, Card, Stat, cx } from "@/components/ui";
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

function CheckIcon({ done }: { done: boolean }) {
  return done ? (
    <svg viewBox="0 0 20 20" aria-hidden="true" className="size-5 shrink-0 text-white">
      <circle cx="10" cy="10" r="9" className="fill-ink stroke-ink" strokeWidth="1.5" />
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
    <section aria-labelledby="first-steps" className="rounded-xl border border-line bg-white">
      <header className="flex flex-wrap items-start justify-between gap-3 border-b border-line px-5 py-4">
        <div className="min-w-0">
          <h2 id="first-steps" className="text-base font-semibold">Get your website ready for customers</h2>
          <div className="mt-2 flex items-center gap-3">
            {/* A single ratio against its limit: a meter, same hue for track and fill. */}
            <div role="meter" aria-valuemin={0} aria-valuemax={steps.length} aria-valuenow={doneCount}
              aria-label="First steps done" className="h-1.5 w-32 overflow-hidden rounded-full bg-brand-100">
              <div className="h-full rounded-full bg-brand-600" style={{ width: `${(doneCount / steps.length) * 100}%` }} />
            </div>
            <span className="text-sm tabular-nums text-stone-600">{doneCount} of {steps.length} done</span>
          </div>
        </div>
        <button onClick={() => { localStorage.setItem(hiddenKey, "1"); setHidden(true); }}
          className="-mr-2 inline-flex min-h-10 items-center rounded-lg px-2 text-sm font-medium text-stone-600 hover:bg-stone-100 hover:text-ink max-sm:min-h-11">
          Hide
        </button>
      </header>
      <ol className="divide-y divide-line">
        {steps.map((s, i) => (
          <li key={s.title} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-5 py-3.5">
            <CheckIcon done={s.done} />
            <div className="min-w-0 flex-1">
              <div className={cx("text-sm font-medium", s.done && "text-stone-600")}>
                <span className="sr-only">{s.done ? "Done: " : "To do: "}</span>{s.title}
              </div>
              {!s.done && <div className="text-sm text-stone-600">{s.body}</div>}
            </div>
            {!s.done && s.href && (
              <Link href={s.href} className="inline-flex h-9 items-center rounded-lg border border-line px-3 text-sm font-medium hover:bg-stone-50 max-sm:h-11">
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

/**
 * Reach: three headline numbers (stat tiles, not a chart) and visits per day. A young site is measured from the
 * day it went live, never padded with days it didn't exist; with no visits yet it says so instead of drawing an
 * empty axis.
 */
export function Reach({ dashboard }: { dashboard: CustomerDashboard }) {
  const { stats, website } = dashboard;
  const { copied, copy } = useCopy(website?.url);
  const publishedAt = website?.published_at ? new Date(website.published_at) : null;
  const young = publishedAt !== null && Date.now() - publishedAt.getTime() < 29 * DAY_MS;
  const period = young && website?.published_at ? `Since ${fmtDate(website.published_at)}` : "Last 30 days";
  const startDay = young && website?.published_at ? website.published_at.slice(0, 10) : null;
  const series = (stats.page_views_daily ?? [])
    .filter((d) => !startDay || d.day >= startDay)
    .map((d) => ({ day: d.day, value: d.count }));
  const live = website?.status === "published";
  const noVisits = stats.page_views_30d === 0;

  return (
    <section aria-labelledby="reach" className="grid gap-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="reach" className="text-base font-semibold">How people find you</h2>
        <span className="text-sm text-stone-600">{period}</span>
      </div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <Stat label="Visits" value={stats.page_views_30d} hint="Times your website was opened" />
        <Stat label="Phone taps" value={stats.phone_clicks_30d} hint="Taps on your call button" />
        <Stat label="Inquiries" value={stats.leads_30d} hint="Messages from your contact form" />
      </div>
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
    </section>
  );
}

"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { FollowUps } from "@/components/follow-ups";
import { Needs } from "@/components/needs";
import { usePortalAccess } from "@/components/portal-access";
import { FirstSteps, Reach } from "@/components/portal-overview";
import { Alert, Badge, Card, Empty } from "@/components/ui";
import { api, problemMessage } from "@/lib/api";
import type { CustomerDashboard, Insights, Media } from "@/lib/types";

export default function PortalOverview() {
  const router = useRouter();
  const { owner } = usePortalAccess();
  const [dashboard, setDashboard] = useState<CustomerDashboard | null>(null);
  const [media, setMedia] = useState<Media[]>([]);
  const [insights, setInsights] = useState<Insights | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    // The payment page sends people back here; the plan and its payments are on the billing page.
    if (new URLSearchParams(window.location.search).has("payment")) {
      router.replace(`/portal/billing${window.location.search}`);
      return;
    }
    api<CustomerDashboard>("/customer/dashboard").then(setDashboard).catch((err) => setError(problemMessage(err)));
    api<Insights>("/customer/insights").then(setInsights).catch(() => {});
    if (owner) api<Media[]>("/customer/media").then(setMedia).catch(() => {});
  }, [router, owner]);

  if (error) return <Alert tone="amber">{error}</Alert>;
  if (!dashboard) return null;
  const site = dashboard.website;
  return (
    <div className="grid grid-cols-1 gap-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-2xl font-semibold tracking-tight">{dashboard.business.name}</h1>
          {site?.url && (
            <a href={site.url} target="_blank" rel="noopener" className="break-all text-sm text-brand-700 underline">{site.url}</a>
          )}
        </div>
        {site && <Badge>{site.status}</Badge>}
      </div>
      {owner && <FirstSteps dashboard={dashboard} media={media} />}
      <FollowUps />
      {/* unanswered questions are already in the list above */}
      {owner && insights && <Needs needs={insights.needs.filter((n) => n.key !== "questions")} />}
      <Reach dashboard={dashboard} />
      <Card title="Latest messages from your website">
        {dashboard.recent_leads.length === 0 ? (
          <Empty>Messages from your website&apos;s contact form will appear here.</Empty>
        ) : (
          <ul className="divide-y divide-line">
            {dashboard.recent_leads.map((l) => (
              <li key={l.id} className="py-3 text-sm">
                <div className="flex justify-between gap-4">
                  <span className="font-medium">{l.name}</span>
                  <span className="text-stone-500">{new Date(l.created_at).toLocaleDateString()}</span>
                </div>
                <div className="text-stone-600">{[l.email, l.phone].filter(Boolean).join(" · ")}</div>
                <p className="mt-1">{l.message}</p>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}

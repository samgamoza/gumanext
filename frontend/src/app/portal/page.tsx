"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { FollowUps } from "@/components/follow-ups";
import { Needs } from "@/components/needs";
import { usePortalAccess } from "@/components/portal-access";
import { FirstSteps, ShopHeader, Visits } from "@/components/portal-overview";
import { SiteWaiting } from "@/components/site-waiting";
import { Alert, Card, Empty } from "@/components/ui";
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
  return (
    <>
    <div className="mb-4 empty:hidden"><SiteWaiting show={dashboard.website?.site_waiting ?? false} /></div>
    <div className="overflow-hidden rounded-2xl bg-white shadow-[0_1.5rem_4rem_-2rem_rgb(2_27_75/0.35)]">
      <ShopHeader dashboard={dashboard} />
      {/* Two columns of panes on a wide screen. On a phone they are one list, in the order an owner needs them. */}
      <div className="lattice flex flex-col lg:grid lg:grid-cols-[minmax(0,1.9fr)_minmax(0,1fr)]">
        <div className="max-lg:contents lg:border-r lg:border-line [&>*]:border-b [&>*]:border-line lg:[&>*:last-child]:border-b-0">
          <div className="order-1"><FollowUps /></div>
          <div className="order-4"><Visits dashboard={dashboard} /></div>
          <div className="order-6">
          <Card title="Latest messages from your website">
            {dashboard.recent_leads.length === 0 ? (
              <Empty>Messages from your website&apos;s contact form will appear here.</Empty>
            ) : (
              <ul className="divide-y divide-line">
                {dashboard.recent_leads.map((l) => (
                  <li key={l.id} className="py-4">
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
        </div>
        <div className="max-lg:contents [&>*]:border-b [&>*]:border-line [&>*:empty]:hidden">
          <div className="order-3">{owner && <FirstSteps dashboard={dashboard} media={media} />}</div>
          {/* unanswered questions are already in the list of who is waiting */}
          <div className="order-5">{owner && insights && <Needs needs={insights.needs.filter((n) => n.key !== "questions")} />}</div>
        </div>
      </div>
    </div>
    </>
  );
}

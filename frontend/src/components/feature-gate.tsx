"use client";

import { useCallback, useEffect, useState } from "react";
import { Alert, Card } from "@/components/ui";
import { UpgradeButton } from "@/components/upgrade-button";
import { api, problemMessage } from "@/lib/api";
import type { FeatureAccess } from "@/lib/types";
import { BRAND } from "@/lib/brand";

const UPSELL: Record<string, { plan: string; label: string; pitch: string }> = {
  custom_domain: { plan: "professional", label: "Professional", pitch: "Put your website on your own domain and get matching email addresses like info@yourbusiness.ph." },
  crm: { plan: "business", label: "Business", pitch: "Every inquiry from your website, bookings and chat, in one simple pipeline." },
  booking: { plan: "business", label: "Business", pitch: "Let customers book appointments on your website, around the clock." },
  ai_chatbot: { plan: "business", label: "Business", pitch: "An assistant on your website that answers questions from your own information and collects leads." },
  automation: { plan: "business", label: "Business", pitch: "Thank new leads, remind customers before appointments, and follow up automatically." },
  integrations: { plan: "business", label: "Business", pitch: `Connect ${BRAND} to your other tools with API keys and webhooks.` },
};

/** Renders children only when the plan includes `feature`; otherwise an upgrade card. */
export function FeatureGate({ feature, children }: { feature: string; children: React.ReactNode }) {
  const [access, setAccess] = useState<FeatureAccess | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(() => {
    api<FeatureAccess>("/customer/features").then(setAccess).catch((e) => setError(problemMessage(e)));
  }, []);
  useEffect(load, [load]);

  if (error) return <Alert tone="amber">{error}</Alert>;
  if (!access) return null;
  if (access.features[feature]) return <>{children}</>;

  const upsell = UPSELL[feature];
  if (!upsell) return <Card><p className="py-4 text-sm text-stone-600">This isn&apos;t available yet.</p></Card>;
  return (
    <Card>
      <div className="grid max-w-xl gap-3 py-4">
        <p className="text-xs font-semibold uppercase tracking-wide text-brand-700">Available on {upsell.label}</p>
        <h2 className="text-xl font-semibold tracking-tight">{upsell.pitch}</h2>
        <p className="text-sm text-stone-600">
          You&apos;re on the {access.plan} plan. Inquiries are already being saved, so you&apos;ll see your history as soon as you upgrade.
        </p>
        <UpgradeButton plan={upsell.plan} label={upsell.label} onUpgraded={load} />
      </div>
    </Card>
  );
}

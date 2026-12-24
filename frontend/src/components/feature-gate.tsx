"use client";

import { usePortalAccess } from "@/components/portal-access";
import { Card } from "@/components/ui";
import { UpgradeButton } from "@/components/upgrade-button";
import { BRAND } from "@/lib/brand";

const UPSELL: Record<string, { plan: string; label: string; pitch: string }> = {
  custom_domain: { plan: "professional", label: "Professional", pitch: "Put your website on your own domain and get matching email addresses like info@yourbusiness.ph." },
  crm: { plan: "business", label: "Business", pitch: "Every inquiry from your website, bookings and chat, in one simple list." },
  booking: { plan: "business", label: "Business", pitch: "Let customers ask for a time on your website, around the clock. You approve each one, or let it confirm by itself." },
  ai_chatbot: { plan: "business", label: "Business", pitch: "An assistant on your website that answers questions from your own information and collects inquiries." },
  automation: { plan: "business", label: "Business", pitch: "Thank new customers, remind them before appointments, and follow up automatically." },
  integrations: { plan: "business", label: "Business", pitch: `Connect ${BRAND} to your other tools with API keys and webhooks.` },
  business_insights: { plan: "professional", label: "Professional", pitch: "See what customers ask about most, and what came of it." },
};

/** Renders children only when the plan includes `feature`; otherwise an upgrade card. */
export function FeatureGate({ feature, children }: { feature: string; children: React.ReactNode }) {
  const { access, owner, reload } = usePortalAccess();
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
        {owner ? <UpgradeButton plan={upsell.plan} label={upsell.label} onUpgraded={reload} />
          : <p className="text-sm text-stone-600">Only the owner can change the plan.</p>}
      </div>
    </Card>
  );
}

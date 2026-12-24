"use client";

import { useCallback, useEffect, useState } from "react";
import { usePortalAccess } from "@/components/portal-access";
import { Alert, Card } from "@/components/ui";
import { UpgradeButton } from "@/components/upgrade-button";
import { api } from "@/lib/api";
import type { ChatbotUsage } from "@/lib/types";

/** How much of the plan's monthly allowance the assistant has used; offers Business once it runs out. */
export function AssistantUsage() {
  const { owner, reload } = usePortalAccess();
  const [u, setU] = useState<ChatbotUsage | null>(null);
  const load = useCallback(() => { api<ChatbotUsage>("/customer/chatbot/usage").then(setU).catch(() => setU(null)); }, []);
  useEffect(load, [load]);
  if (!u) return null;
  if (u.limit === null) {
    return (
      <Card title="Assistant conversations this month">
        <p className="text-sm text-stone-600">
          Your plan has no limit. The assistant has answered <strong>{u.answered}</strong> conversation{u.answered === 1 ? "" : "s"} this month.
        </p>
      </Card>
    );
  }
  const pct = Math.min(100, Math.round((u.answered / u.limit) * 100));
  const used = u.remaining === 0;
  return (
    <Card title="Assistant conversations this month">
      <div className="grid gap-3">
        <p className="text-sm">
          <strong>{u.answered}</strong> of <strong>{u.limit}</strong> free conversations answered.
        </p>
        <div className="h-2 overflow-hidden rounded-full bg-stone-100" role="progressbar" aria-valuenow={u.answered} aria-valuemin={0} aria-valuemax={u.limit} aria-label="Free conversations used this month">
          <div className={`h-full ${used ? "bg-amber-500" : "bg-brand-600"}`} style={{ width: `${pct}%` }} />
        </div>
        {used && (
          <Alert tone="amber">
            The allowance is used up until next month. Visitors can still leave their phone or email for you, but the assistant won&apos;t answer their questions.
            {u.missed > 0 && ` ${u.missed} visitor${u.missed === 1 ? "" : "s"} came after it ran out.`}{" "}
            The Business plan has no monthly limit.
          </Alert>
        )}
        {used && owner && <div><UpgradeButton plan="business" label="Business" onUpgraded={() => { reload(); load(); }} /></div>}
      </div>
    </Card>
  );
}

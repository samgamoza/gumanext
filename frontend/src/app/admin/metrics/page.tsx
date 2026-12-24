"use client";

import { useEffect, useState } from "react";
import { PageHeader } from "@/components/page-header";
import { Alert, Card, Select } from "@/components/ui";
import { api, money, problemMessage } from "@/lib/api";
import type { PlatformMetric, PlatformMetrics } from "@/lib/types";

function show(m: PlatformMetric, data: PlatformMetrics): string {
  if (m.value === null) return "Not known yet";
  if (m.unit === "money") return money(m.value, data.currency);
  if (m.unit === "percent") return `${m.value}%`;
  if (m.unit === "micros") return new Intl.NumberFormat("en", { style: "currency", currency: data.ai_cost_currency, maximumFractionDigits: 4 }).format(m.value / 1e6);
  return new Intl.NumberFormat("en").format(m.value);
}

/** Every number beside the definition it was counted by. What can't be known says so instead of showing a zero. */
export default function MetricsPage() {
  const [days, setDays] = useState(30);
  const [data, setData] = useState<PlatformMetrics | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let current = true;
    setError("");
    api<PlatformMetrics>(`/analytics/platform?days=${days}`).then((d) => { if (current) setData(d); }).catch((e) => { if (current) setError(problemMessage(e)); });
    return () => { current = false; };
  }, [days]);

  return (
    <>
      <PageHeader title="Company metrics" description="Counted from saved records, each with its definition."
        actions={
          <Select aria-label="Period" className="w-40" value={days} onChange={(e) => setDays(Number(e.target.value))}>
            {[7, 30, 90, 365].map((d) => <option key={d} value={d}>Last {d} days</option>)}
          </Select>
        } />
      {error && <Alert>{error}</Alert>}
      <div className="grid gap-6">
        {data?.sections.map((s) => (
          <Card key={s.key} title={s.title}>
            <dl className="divide-y divide-line text-sm">
              {s.metrics.map((m) => (
                <div key={m.key} className="grid gap-x-6 gap-y-1 py-3 first:pt-0 last:pb-0 sm:grid-cols-[minmax(0,1fr)_auto]">
                  <dt><span className="font-medium">{m.label}</span><span className="block text-stone-600">{m.definition}</span></dt>
                  <dd className="sm:text-right">
                    <span className={m.value === null ? "text-stone-600" : "text-lg font-semibold tabular-nums"}>{show(m, data)}</span>
                    {m.missing && <span className="block max-w-64 text-xs text-stone-600">{m.missing}</span>}
                  </dd>
                </div>
              ))}
            </dl>
          </Card>
        ))}
      </div>
    </>
  );
}

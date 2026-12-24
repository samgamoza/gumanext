"use client";

import { useEffect, useState } from "react";
import { FeatureGate } from "@/components/feature-gate";
import { Needs } from "@/components/needs";
import { PageHeader } from "@/components/page-header";
import { Alert, Card, Empty, Select, Stat } from "@/components/ui";
import { api, problemMessage } from "@/lib/api";
import type { Insights } from "@/lib/types";

const SOURCES: Record<string, string> = { contact_form: "Contact form", booking: "Bookings", chatbot: "Website chat", phone: "Phone" };

export default function InsightsPage() {
  const [days, setDays] = useState(30);
  const [data, setData] = useState<Insights | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let current = true;
    setError("");
    api<Insights>(`/customer/insights?days=${days}`).then((d) => { if (current) setData(d); }).catch((e) => { if (current) setError(problemMessage(e)); });
    return () => { current = false; };
  }, [days]);

  const sources = Object.entries(data?.inquiries.by_source ?? {}).sort((a, b) => b[1] - a[1]);
  return (
    <>
      <PageHeader title="Business Insights" description="What happened on your website, counted from your own records."
        actions={
          <Select aria-label="Period" className="w-40" value={days} onChange={(e) => setDays(Number(e.target.value))}>
            {[7, 30, 90].map((d) => <option key={d} value={d}>Last {d} days</option>)}
          </Select>
        } />
      {error && <Alert tone="amber">{error}</Alert>}
      {data && (
        <div className="grid gap-6">
          <Card title={`Your last ${data.days} days`}>
            {data.summary.length === 0 ? <Empty>Nothing to report yet. Visits, inquiries and bookings will be summed up here as they come in.</Empty>
              : <ul className="grid gap-2 text-base">{data.summary.map((line) => <li key={line}>{line}</li>)}</ul>}
          </Card>
          <Needs needs={data.needs} />
          {data.summary.length > 0 && (
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              <Stat label="New people" value={data.inquiries.total} hint={data.inquiries.previous === null ? "Got in touch" : `${data.inquiries.previous} in the ${data.days} days before`} />
              <Stat label="Questions answered" value={data.assistant.answered} hint="By your assistant" />
              <Stat label="Bookings" value={data.bookings.total} hint={`${data.bookings.completed} done, ${data.bookings.cancelled} cancelled, ${data.bookings.no_show} didn't come`} />
              <Stat label="Follow-ups run" value={data.follow_ups_run} hint="Automatic follow-ups" />
            </div>
          )}
          {sources.length > 0 && (
            <Card title="How people got in touch">
              <ul className="divide-y divide-line text-sm">
                {sources.map(([key, count]) => (
                  <li key={key} className="flex justify-between gap-4 py-2.5"><span>{SOURCES[key] ?? key}</span><span className="tabular-nums">{count}</span></li>
                ))}
              </ul>
            </Card>
          )}
          <FeatureGate feature="business_insights">
            <Card title="What people ask about most">
              {!data.common_questions?.length ? <Empty>Once your assistant has answered some questions, the most common topics are listed here.</Empty> : (
                <ol className="divide-y divide-line text-sm">
                  {data.common_questions.map((q) => (
                    <li key={q.topic} className="flex justify-between gap-4 py-2.5"><span>{q.topic}</span><span className="whitespace-nowrap tabular-nums text-stone-600">{q.times} time{q.times === 1 ? "" : "s"}</span></li>
                  ))}
                </ol>
              )}
            </Card>
            <Card title="What came of it">
              <ul className="divide-y divide-line text-sm">
                {data.outcomes?.map((o) => (
                  <li key={o.kind} className="flex justify-between gap-4 py-3">
                    <div><p className="font-medium">{o.label}</p><p className="text-stone-600">{o.definition}</p></div>
                    <span className="text-lg font-semibold tabular-nums">{o.count}</span>
                  </li>
                ))}
              </ul>
            </Card>
          </FeatureGate>
        </div>
      )}
    </>
  );
}

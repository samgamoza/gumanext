"use client";

import { useCallback, useEffect, useState } from "react";
import { PageHeader } from "@/components/page-header";
import { Stat, cx } from "@/components/ui";
import { api } from "@/lib/api";
import type { PipelineSummary } from "@/lib/types";
import { PlaybookTab } from "./playbook";
import { ProspectsTab } from "./prospects";
import { StatusTab } from "./status";
import { TasksTab } from "./tasks";

const TABS = ["Prospects", "Playbook", "Tasks", "Status"] as const;
type Tab = (typeof TABS)[number];

export default function PipelinePage() {
  const [tab, setTab] = useState<Tab>("Prospects");
  const [summary, setSummary] = useState<PipelineSummary | null>(null);

  const load = useCallback(() => { api<PipelineSummary>("/pipeline/summary").then(setSummary).catch(() => {}); }, []);
  useEffect(load, [load]);

  const s = summary?.stages;
  return (
    <>
      <PageHeader title="Pipeline"
        description="Every business with a draft or live site, and the texts, emails and calls that move it toward a claim." />
      <div className="mb-6 grid grid-cols-2 gap-3 md:grid-cols-5">
        <Stat label="Ready to contact" value={summary?.ready ?? "—"} hint="Reachable and not on hold" />
        <Stat label="Contacted" value={s?.contacted ?? "—"} />
        <Stat label="Engaged" value={s ? s.engaged + s.conversation : "—"} hint="Opened, clicked or talked" />
        <Stat label="Claimed" value={s ? s.claimed + s.won : "—"} hint={s ? `${s.won} paying` : undefined} />
        <Stat label="Closed" value={s ? s.lost + s.do_not_contact : "—"} hint={s ? `${s.do_not_contact} do not contact` : undefined} />
      </div>
      <div className="mb-4 flex gap-1 overflow-x-auto overflow-y-hidden border-b border-line" role="tablist">
        {TABS.map((t) => (
          <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)} className={cx(
            "-mb-px whitespace-nowrap border-b-2 px-3 py-2 text-sm font-medium",
            tab === t ? "border-brand-600 text-ink" : "border-transparent text-stone-500 hover:text-ink",
          )}>{t}</button>
        ))}
      </div>
      {tab === "Prospects" && <ProspectsTab />}
      {tab === "Playbook" && <PlaybookTab />}
      {tab === "Tasks" && <TasksTab onChange={load} />}
      {tab === "Status" && <StatusTab />}
    </>
  );
}

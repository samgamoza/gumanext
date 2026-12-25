"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { PageHeader } from "@/components/page-header";
import { Alert, Badge, Button, Card, Empty, ScoreBar, Table, Td, cx } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import type { Page, WebsiteSummary } from "@/lib/types";
import { DraftsTab } from "./drafts";

const TABS = ["Sites", "Drafts before outreach"] as const;

export default function WebsitesPage() {
  const [data, setData] = useState<Page<WebsiteSummary> | null>(null);
  const [notice, setNotice] = useState<{ tone: "red" | "green"; text: string } | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [tab, setTab] = useState<(typeof TABS)[number]>("Sites");

  const load = useCallback(() => {
    api<Page<WebsiteSummary>>("/websites?page_size=100").then(setData);
  }, []);
  useEffect(load, [load]);

  async function act(w: WebsiteSummary, action: "publish" | "regenerate" | "unpublish") {
    setBusy(`${w.id}:${action}`);
    setNotice(null);
    try {
      await api(`/websites/${w.id}/${action}`, { body: action === "regenerate" ? { publish: false } : {} });
      setNotice({ tone: "green", text: `${w.subdomain}: ${action} complete.` });
      load();
    } catch (err) {
      setNotice({ tone: "red", text: err instanceof ApiError ? err.message : "Request failed" });
    } finally {
      setBusy(null);
    }
  }

  return (
    <>
      <PageHeader title="Websites" description="Generated sites, their quality gate, and publication state." />
      <div className="mb-4 flex gap-1 overflow-x-auto overflow-y-hidden border-b border-line" role="tablist">
        {TABS.map((t) => (
          <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)} className={cx(
            "-mb-px whitespace-nowrap border-b-2 px-3 py-2 text-sm font-medium",
            tab === t ? "border-ube-700 text-ink" : "border-transparent text-stone-500 hover:text-ink",
          )}>{t}</button>
        ))}
      </div>
      {tab === "Drafts before outreach" ? <DraftsTab /> : <>
      {notice && <div className="mb-4"><Alert tone={notice.tone}>{notice.text}</Alert></div>}
      <Card>
        {data && data.items.length === 0 ? (
          <Empty>No websites yet. Generate one from the Businesses page.</Empty>
        ) : (
          <Table stack head={["Website", "Template", "Quality", "Version", "Status", ""]}>
            {data?.items.map((w) => (
              <tr key={w.id}>
                <Td>
                  <Link href={`/admin/websites/${w.id}`} className="font-medium underline decoration-stone-300 underline-offset-2 hover:decoration-ink">{w.business_name}</Link>
                  <br />
                  {w.url ? (
                    <a href={w.url} target="_blank" rel="noopener" className="text-xs text-ube-700 underline">{w.subdomain}</a>
                  ) : <span className="text-xs text-stone-500">{w.subdomain}</span>}
                </Td>
                <Td className="font-mono text-xs text-stone-600">{w.template_slug}</Td>
                <Td><span title={w.quality_report?.issues.join("\n")}><ScoreBar value={w.quality_score} /></span></Td>
                <Td className="tabular-nums">v{w.version}</Td>
                <Td>
                  <div className="flex gap-1.5">
                    <Badge>{w.status}</Badge>
                    {w.is_claimed && <Badge tone="green">claimed</Badge>}
                  </div>
                </Td>
                <Td className="whitespace-nowrap text-right">
                  <div className="inline-flex gap-1.5">
                    <Button size="sm" variant="secondary" busy={busy === `${w.id}:regenerate`} onClick={() => act(w, "regenerate")}>Regenerate</Button>
                    {w.status === "published" ? (
                      <Button size="sm" variant="danger" busy={busy === `${w.id}:unpublish`} onClick={() => act(w, "unpublish")}>Unpublish</Button>
                    ) : (
                      <Button size="sm" busy={busy === `${w.id}:publish`} onClick={() => act(w, "publish")}>Publish</Button>
                    )}
                  </div>
                </Td>
              </tr>
            ))}
          </Table>
        )}
      </Card>
      </>}
    </>
  );
}

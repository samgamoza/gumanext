"use client";

import { useCallback, useEffect, useState } from "react";
import { useUser } from "@/components/auth-guard";
import { Alert, Badge, Button, Card, Empty, Table, Td } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import type { DraftRow } from "@/lib/types";

export function DraftsTab() {
  const admin = useUser().role === "admin";
  const [drafts, setDrafts] = useState<DraftRow[] | null>(null);
  const [heldOnly, setHeldOnly] = useState(true);
  const [notice, setNotice] = useState<{ tone: "red" | "green"; text: string } | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const load = useCallback(() => {
    setDrafts(null);
    api<DraftRow[]>(`/pipeline/drafts${heldOnly ? "?held=true" : ""}`).then(setDrafts)
      .catch(() => setNotice({ tone: "red", text: "The drafts could not be loaded." }));
  }, [heldOnly]);
  useEffect(load, [load]);

  async function act(d: DraftRow, action: "prepare" | "approve") {
    setBusy(`${d.website_id}:${action}`);
    setNotice(null);
    try {
      const row = await api<DraftRow>(`/pipeline/drafts/${d.website_id}/${action}`, { body: {}, timeoutMs: 120_000 });
      setNotice({ tone: row.ready ? "green" : "red", text: row.ready
        ? `${d.business_name}: ready for outreach.`
        : `${d.business_name}: still held. ${row.issues.join(" ")}` });
      load();
    } catch (err) {
      setNotice({ tone: "red", text: err instanceof ApiError ? err.message : "Request failed" });
    } finally {
      setBusy(null);
    }
  }

  return (
    <>
      {notice && <div className="mb-4"><Alert tone={notice.tone}>{notice.text}</Alert></div>}
      <Card title="Private drafts" actions={
        <label className="flex items-center gap-2 whitespace-nowrap text-sm text-stone-600">
          <input type="checkbox" checked={heldOnly} onChange={(e) => setHeldOnly(e.target.checked)} />
          Held for review only
        </label>
      }>
        {drafts === null ? <Empty>Loading…</Empty>
          : drafts.length === 0 ? <Empty>{heldOnly ? "No drafts are held. Every reviewed draft is ready for outreach." : "No drafts have been reviewed yet."}</Empty> : (
            <Table stack head={["Business", "Outreach", "What the review found", "Reviewed", ""]}>
              {drafts.map((d) => (
                <tr key={d.website_id}>
                  <Td>
                    <div className="font-medium">{d.business_name}</div>
                    <div className="text-xs text-stone-500">{d.subdomain}</div>
                  </Td>
                  <Td>
                    <div className="flex gap-1.5">
                      <Badge tone={d.ready ? "green" : "amber"}>{d.ready ? "ready" : "held"}</Badge>
                      {d.approved && <Badge tone="blue">approved by staff</Badge>}
                    </div>
                  </Td>
                  <Td className="max-w-md text-sm text-stone-600">
                    {d.issues.length ? <ul className="list-disc space-y-0.5 pl-4">{d.issues.map((issue) => <li key={issue}>{issue}</li>)}</ul> : "Nothing"}
                    {d.capture_error && <div className="mt-1 text-xs text-amber-800">Preview image: {d.capture_error}</div>}
                  </Td>
                  <Td className="whitespace-nowrap text-xs text-stone-500">{d.reviewed_at ? new Date(d.reviewed_at).toLocaleDateString() : "—"}</Td>
                  <Td className="whitespace-nowrap text-right">
                    {admin && (
                      <div className="inline-flex gap-1.5">
                        <Button size="sm" variant="secondary" busy={busy === `${d.website_id}:prepare`} onClick={() => act(d, "prepare")}>Review again</Button>
                        {!d.ready && <Button size="sm" busy={busy === `${d.website_id}:approve`} onClick={() => act(d, "approve")}>Approve anyway</Button>}
                      </div>
                    )}
                  </Td>
                </tr>
              ))}
            </Table>
          )}
      </Card>
    </>
  );
}

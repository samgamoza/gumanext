"use client";

import { useEffect, useState } from "react";
import { PageHeader } from "@/components/page-header";
import { Badge, Button, Card, Empty, Field, Input, Table, Td } from "@/components/ui";
import { api } from "@/lib/api";
import type { AuditEntry, Page } from "@/lib/types";

const PAGE_SIZE = 50;

function summary(data: Record<string, unknown>): string {
  return Object.entries(data)
    .map(([key, value]) => `${key}: ${typeof value === "object" && value !== null ? JSON.stringify(value) : String(value)}`)
    .join(" · ");
}

export default function ActivityPage() {
  const [filters, setFilters] = useState({ action: "", entity_type: "" });
  const [applied, setApplied] = useState(filters);
  const [page, setPage] = useState(1);
  const [data, setData] = useState<Page<AuditEntry> | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    setData(null);
    setFailed(false);
    const query = new URLSearchParams({ page: String(page), page_size: String(PAGE_SIZE),
      ...(applied.action && { action: applied.action }), ...(applied.entity_type && { entity_type: applied.entity_type }) });
    api<Page<AuditEntry>>(`/admin/audit-logs?${query}`).then(setData).catch(() => setFailed(true));
  }, [applied, page]);

  const pages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1;
  return (
    <>
      <PageHeader title="Activity log" description="Who changed what: every staff action and every automatic change the system records." />
      <Card className="mb-6">
        <form className="grid items-end gap-4 sm:grid-cols-[1fr_1fr_auto]" onSubmit={(e) => { e.preventDefault(); setPage(1); setApplied({ action: filters.action.trim(), entity_type: filters.entity_type.trim() }); }}>
          <Field label="Action" hint="Exact name, e.g. outreach.playbook_updated">
            <Input value={filters.action} onChange={(e) => setFilters({ ...filters, action: e.target.value })} />
          </Field>
          <Field label="About" hint="Exact type, e.g. website, user, playbook">
            <Input value={filters.entity_type} onChange={(e) => setFilters({ ...filters, entity_type: e.target.value })} />
          </Field>
          <div className="pb-6"><Button type="submit" variant="secondary">Filter</Button></div>
        </form>
      </Card>
      <Card title={data ? `${data.total.toLocaleString()} entries` : "Entries"}>
        {failed ? <Empty>The log could not be loaded. Reload the page to try again.</Empty>
          : data === null ? <Empty>Loading…</Empty>
          : data.items.length === 0 ? <Empty>Nothing matches.</Empty> : (
            <>
              <Table stack head={["When", "Who", "Action", "About", "Details"]}>
                {data.items.map((entry) => (
                  <tr key={entry.id}>
                    <Td className="whitespace-nowrap text-xs tabular-nums text-stone-500">{new Date(entry.created_at).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "medium" })}</Td>
                    <Td>
                      <Badge tone={entry.actor_id ? "blue" : "gray"}>{entry.actor_id ? entry.actor_role ?? "user" : "system"}</Badge>
                      {entry.ip_address && <div className="mt-0.5 text-xs text-stone-500">{entry.ip_address}</div>}
                    </Td>
                    <Td className="font-mono text-xs">{entry.action}</Td>
                    <Td className="text-xs text-stone-600">
                      {entry.entity_type}
                      {entry.entity_id && <div className="max-w-40 truncate font-mono text-stone-500" title={entry.entity_id}>{entry.entity_id}</div>}
                    </Td>
                    <Td className="max-w-md break-words text-xs text-stone-600">{summary(entry.data) || "—"}</Td>
                  </tr>
                ))}
              </Table>
              <div className="mt-4 flex items-center justify-between text-sm text-stone-600">
                <span>Page {page} of {pages}</span>
                <span className="flex gap-2">
                  <Button size="sm" variant="secondary" disabled={page <= 1} onClick={() => setPage(page - 1)}>Newer</Button>
                  <Button size="sm" variant="secondary" disabled={page >= pages} onClick={() => setPage(page + 1)}>Older</Button>
                </span>
              </div>
            </>
          )}
      </Card>
    </>
  );
}

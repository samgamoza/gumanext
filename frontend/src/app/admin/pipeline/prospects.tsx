"use client";

import { useEffect, useState } from "react";
import { Badge, Button, Card, Empty, ScoreBar, Select, Table, Td } from "@/components/ui";
import { api } from "@/lib/api";
import type { ProspectActivity, ProspectDetail, ProspectRow, ProspectStage } from "@/lib/types";

const STAGES: ProspectStage[] = ["new", "contacted", "engaged", "conversation", "claimed", "won", "lost", "do_not_contact"];
const STAGE_TONE: Record<ProspectStage, "gray" | "blue" | "amber" | "green" | "red"> = {
  new: "gray", contacted: "blue", engaged: "amber", conversation: "amber", claimed: "green", won: "green",
  lost: "gray", do_not_contact: "red",
};
const CHANNEL_LABEL: Record<string, string> = { email: "Email", phone: "Phone" };

const ACTIVITY_LABEL: Record<string, string> = {
  draft_ready: "Draft site ready", site_published: "Site published", email_sent: "Email sent", sms_sent: "Text sent",
  email_opened: "Email opened", link_clicked: "Link clicked", unsubscribed: "Opted out", claim_started: "Claim started",
  claim_approved: "Claim approved", claim_rejected: "Claim rejected", subscribed: "Moved to a paid plan",
  churned: "Back to the free plan", suppressed: "Added to do-not-contact", call: "Call", note: "Note",
  stage_changed: "Stage changed by staff", assigned: "Assigned", task_done: "Task done",
  assistant_chat: "Asked the claim assistant", handoff_requested: "Asked for a person",
};
const OUTCOME_LABEL: Record<string, string> = {
  CONNECTED_INTERESTED: "interested", CONNECTED_NOT_INTERESTED: "not interested", NO_ANSWER: "no answer",
  VOICEMAIL: "voicemail", WRONG_NUMBER: "wrong number", DO_NOT_CALL: "asked not to be called",
  CALLBACK_REQUESTED: "asked for a callback",
};

const when = (iso: string | null) => (iso ? new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : "—");
const text = (v: unknown) => (typeof v === "string" && v ? v : null);

function detail(a: ProspectActivity): string | null {
  const d = a.data;
  const parts = [
    text(d.outcome) && (OUTCOME_LABEL[d.outcome as string] ?? String(d.outcome)),
    text(d.subject), text(d.text), text(d.title), text(d.notes),
    text(d.callback_at) && `callback ${when(d.callback_at as string)}`,
    text(d.reason) && `reason: ${d.reason}`,
    text(d.stage_to) && `stage: ${String(d.stage_from).replaceAll("_", " ")} → ${String(d.stage_to).replaceAll("_", " ")}`,
  ].filter(Boolean);
  return parts.length ? parts.join(" · ") : null;
}

function Timeline({ businessId }: { businessId: string }) {
  const [data, setData] = useState<ProspectDetail | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    setData(null);
    setFailed(false);
    api<ProspectDetail>(`/pipeline/prospects/${businessId}`).then(setData).catch(() => setFailed(true));
  }, [businessId]);

  if (failed) return <p className="text-sm text-red-700">The timeline could not be loaded.</p>;
  if (!data) return <p className="text-sm text-stone-500">Loading…</p>;
  if (data.timeline.length === 0) return <p className="text-sm text-stone-500">Nothing has happened yet.</p>;
  return (
    <ol className="space-y-2.5">
      {data.timeline.map((a) => (
        <li key={a.id} className="grid gap-x-4 gap-y-0.5 text-sm sm:grid-cols-[11rem_1fr]">
          <span className="text-xs tabular-nums text-stone-500 sm:pt-0.5">{when(a.occurred_at)}</span>
          <span>
            <span className="font-medium">{ACTIVITY_LABEL[a.type] ?? a.type.replaceAll("_", " ")}</span>
            {a.source !== "system" && <span className="ml-2 text-xs text-stone-500">{a.source === "dialer" ? "from the dialer" : a.source === "ai" ? "AI" : "by staff"}</span>}
            {detail(a) && <span className="block break-words text-stone-600">{detail(a)}</span>}
          </span>
        </li>
      ))}
    </ol>
  );
}

export function ProspectsTab() {
  const [stage, setStage] = useState<ProspectStage | "">("");
  const [readyOnly, setReadyOnly] = useState(false);
  const [rows, setRows] = useState<ProspectRow[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [open, setOpen] = useState<string | null>(null);

  useEffect(() => {
    setRows(null);
    setFailed(false);
    const query = new URLSearchParams({ limit: "200", ...(stage && { stage }), ...(readyOnly && { ready: "true" }) });
    api<ProspectRow[]>(`/pipeline/prospects?${query}`).then(setRows).catch(() => setFailed(true));
  }, [stage, readyOnly]);

  return (
    <Card title="Prospects" actions={
      <>
        <label className="flex items-center gap-2 whitespace-nowrap text-sm text-stone-600">
          <input type="checkbox" checked={readyOnly} onChange={(e) => setReadyOnly(e.target.checked)} />
          Ready to contact only
        </label>
        <Select aria-label="Stage" value={stage} onChange={(e) => setStage(e.target.value as ProspectStage | "")}>
          <option value="">All stages</option>
          {STAGES.map((s) => <option key={s} value={s}>{s.replaceAll("_", " ")}</option>)}
        </Select>
      </>
    }>
      {failed ? <Empty>The prospects could not be loaded. Reload the page to try again.</Empty>
        : rows === null ? <Empty>Loading…</Empty>
        : rows.length === 0 ? <Empty>No prospects match. A business becomes a prospect when its draft site passes the quality gate.</Empty> : (
          <Table stack head={["Business", "Stage", "Priority", "Can reach by", "Last reaction", ""]}>
            {rows.map((p) => (
              <ProspectRows key={p.business_id} p={p} open={open === p.business_id}
                toggle={() => setOpen(open === p.business_id ? null : p.business_id)} />
            ))}
          </Table>
        )}
    </Card>
  );
}

function ProspectRows({ p, open, toggle }: { p: ProspectRow; open: boolean; toggle: () => void }) {
  return (
    <>
      <tr>
        <Td>
          <div className="font-medium">{p.business_name}</div>
          <div className="text-xs text-stone-500">{[p.industry, p.city].filter(Boolean).join(" · ") || "—"}</div>
        </Td>
        <Td><Badge tone={STAGE_TONE[p.stage]}>{p.stage}</Badge></Td>
        <Td><span title={p.score_reasons.map(String).join("\n")}><ScoreBar value={p.score} /></span></Td>
        <Td className="text-stone-600">{p.channels.length ? p.channels.map((c) => CHANNEL_LABEL[c] ?? c).join(", ") : <span className="text-stone-500">Nothing usable</span>}</Td>
        <Td className="whitespace-nowrap text-xs text-stone-500">{when(p.last_touch_at)}</Td>
        <Td className="text-right">
          <Button size="sm" variant="secondary" aria-expanded={open} onClick={toggle}>{open ? "Hide timeline" : "Timeline"}</Button>
        </Td>
      </tr>
      {open && (
        <tr>
          <td colSpan={6} className="bg-stone-50 px-4 py-4"><Timeline businessId={p.business_id} /></td>
        </tr>
      )}
    </>
  );
}

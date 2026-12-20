"use client";

import { useCallback, useEffect, useState } from "react";
import { useUser } from "@/components/auth-guard";
import { Alert, Badge, Button, Card, Empty, Field, Input, Select, Table, Td, Textarea } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import type { Playbook, PlaybookStep, StepChannel, StepWhen } from "@/lib/types";

const CHANNELS: Record<StepChannel, string> = {
  sms: "Text", email: "Email", ai_call: "AI call", call_task: "Task for a person",
};
const WHEN: Record<StepWhen, string> = {
  enrolled: "After enrollment",
  not_opened: "No reaction to an earlier step",
  clicked_not_claimed: "Clicked but did not start a claim",
  claim_abandoned: "Started a claim but did not finish",
  no_engagement: "No reaction to anything",
  call_interested: "Said yes on a call",
};
const VARIABLES = "{{ business_name }}, {{ city }}, {{ claim_url }}";

function delay(hours = 0) {
  if (!hours) return "at once";
  return hours % 24 === 0 ? `${hours / 24} day${hours === 24 ? "" : "s"} later` : `${hours} h later`;
}

function trigger(step: PlaybookStep) {
  const base = step.when === "not_opened" && step.ref ? `No reaction to “${step.ref}”` : WHEN[step.when] ?? step.when;
  return `${base}, ${delay(step.hours)}`;
}

function StepEditor({ step, earlier, isNew, onChange, onRemove, onMove }: {
  step: PlaybookStep; earlier: string[]; isNew: boolean;
  onChange: (s: PlaybookStep) => void; onRemove: () => void; onMove: (by: -1 | 1) => void;
}) {
  const set = (patch: Partial<PlaybookStep>) => onChange({ ...step, ...patch });
  return (
    <div className="rounded-lg border border-line p-4">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Field label="Name" hint={isNew ? "Short and unique; it cannot change later." : undefined}>
          <Input required value={step.key} disabled={!isNew} onChange={(e) => set({ key: e.target.value.trim() })} />
        </Field>
        <Field label="Channel">
          <Select value={step.channel} onChange={(e) => set({ channel: e.target.value as StepChannel })}>
            {Object.entries(CHANNELS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </Select>
        </Field>
        <Field label="When">
          <Select value={step.when} onChange={(e) => set({ when: e.target.value as StepWhen })}>
            {Object.entries(WHEN).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </Select>
        </Field>
        <Field label="Wait (hours)">
          <Input type="number" min={0} value={step.hours ?? 0} onChange={(e) => set({ hours: Number(e.target.value) })} />
        </Field>
        {step.when === "not_opened" && (
          <Field label="Earlier step" hint="Must come before this one.">
            <Select value={step.ref ?? ""} onChange={(e) => set({ ref: e.target.value })}>
              <option value="">Choose…</option>
              {earlier.map((key) => <option key={key} value={key}>{key}</option>)}
            </Select>
          </Field>
        )}
        {step.when === "no_engagement" && (
          <Field label="Minimum priority" hint="Leave empty for everyone.">
            <Input type="number" min={0} max={100} value={step.min_score ?? ""}
              onChange={(e) => set({ min_score: e.target.value === "" ? undefined : Number(e.target.value) })} />
          </Field>
        )}
      </div>
      <div className="mt-4 grid gap-4">
        {step.channel === "email" && (
          <Field label="Subject"><Input value={step.subject ?? ""} onChange={(e) => set({ subject: e.target.value })} /></Field>
        )}
        {(step.channel === "email" || step.channel === "sms") && (
          <Field label="Message" hint={step.channel === "sms"
            ? `You can use ${VARIABLES}. A text must say how to opt out, for example “Reply STOP to opt out”.`
            : `You can use ${VARIABLES} and {{ unsubscribe_url }}.`}>
            <Textarea rows={step.channel === "sms" ? 3 : 7} value={step.body ?? ""} onChange={(e) => set({ body: e.target.value })} />
          </Field>
        )}
        {step.channel === "ai_call" && (
          <Field label="Brief for the AI agent" hint="You can use {{ business_name }} and {{ city }}. The dialer receives this with the claim link.">
            <Textarea rows={4} value={step.script ?? ""} onChange={(e) => set({ script: e.target.value })} />
          </Field>
        )}
        {step.channel === "call_task" && (
          <Field label="Task title" hint="You can use {{ business_name }} and {{ city }}.">
            <Input value={step.title ?? ""} onChange={(e) => set({ title: e.target.value })} />
          </Field>
        )}
      </div>
      <div className="mt-4 flex flex-wrap gap-2">
        <Button type="button" size="sm" variant="ghost" onClick={() => onMove(-1)}>Move up</Button>
        <Button type="button" size="sm" variant="ghost" onClick={() => onMove(1)}>Move down</Button>
        <Button type="button" size="sm" variant="danger" onClick={onRemove}>Remove step</Button>
      </div>
    </div>
  );
}

/** Only the fields a step's channel and trigger use, so stale ones are not saved. */
function clean(step: PlaybookStep): PlaybookStep {
  const out: PlaybookStep = { key: step.key, channel: step.channel, when: step.when, hours: step.hours ?? 0 };
  if (step.when === "not_opened") out.ref = step.ref;
  if (step.when === "no_engagement" && step.min_score !== undefined) out.min_score = step.min_score;
  if (step.channel === "email") { out.subject = step.subject; out.body = step.body; }
  if (step.channel === "sms") out.body = step.body;
  if (step.channel === "ai_call" && step.script) out.script = step.script;
  if (step.channel === "call_task") out.title = step.title;
  return out;
}

export function PlaybookTab() {
  const user = useUser();
  const admin = user.role === "admin";
  const [playbook, setPlaybook] = useState<Playbook | null>(null);
  const [failed, setFailed] = useState(false);
  const [draft, setDraft] = useState<PlaybookStep[] | null>(null); // non-null while editing
  const [saved, setSaved] = useState<string[]>([]);
  const [notice, setNotice] = useState<{ tone: "red" | "green"; text: string } | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const load = useCallback(() => {
    api<Playbook[]>("/pipeline/playbooks").then((list) => setPlaybook(list[0] ?? null)).catch(() => setFailed(true));
  }, []);
  useEffect(load, [load]);

  async function patch(key: string, body: Record<string, unknown>, done: string) {
    if (!playbook) return;
    setBusy(key);
    setNotice(null);
    try {
      setPlaybook(await api<Playbook>(`/pipeline/playbooks/${playbook.id}`, { method: "PATCH", body }));
      setNotice({ tone: "green", text: done });
      setDraft(null);
    } catch (err) {
      setNotice({ tone: "red", text: err instanceof ApiError ? err.message : "The change could not be saved." });
    } finally {
      setBusy(null);
    }
  }

  async function loadDefaults() {
    setBusy("defaults");
    try {
      setDraft(await api<PlaybookStep[]>("/pipeline/playbooks/default-steps"));
      setNotice({ tone: "green", text: "The current default steps are loaded below. Nothing changes until you save." });
    } catch {
      setNotice({ tone: "red", text: "The default steps could not be loaded." });
    } finally {
      setBusy(null);
    }
  }

  if (failed) return <Empty>The playbook could not be loaded. Reload the page to try again.</Empty>;
  if (!playbook) return <Empty>Loading…</Empty>;
  const stats = Object.fromEntries(playbook.step_stats.map((s) => [s.key, s]));
  const e = playbook.enrollments;

  if (draft) {
    const update = (i: number, step: PlaybookStep) => setDraft(draft.map((s, n) => (n === i ? step : s)));
    const move = (i: number, by: -1 | 1) => {
      const j = i + by;
      if (j < 0 || j >= draft.length) return;
      const next = [...draft];
      [next[i], next[j]] = [next[j], next[i]];
      setDraft(next);
    };
    return (
      <form onSubmit={(ev) => { ev.preventDefault(); patch("save", { steps: draft.map(clean) }, "Playbook saved. Prospects already enrolled keep the steps they have completed."); }}>
        {notice && <div className="mb-4"><Alert tone={notice.tone}>{notice.text}</Alert></div>}
        <Card title={`Edit steps: ${playbook.name}`} actions={
          <Button type="button" size="sm" variant="secondary" busy={busy === "defaults"} onClick={loadDefaults}>Load the default steps</Button>
        }>
          <p className="mb-4 text-sm text-stone-600">
            Steps are tried from top to bottom on every pass, and a prospect gets at most one message per pass, so the
            order decides which message goes first.
          </p>
          <div className="space-y-4">
            {draft.map((step, i) => (
              <StepEditor key={i} step={step} isNew={!saved.includes(step.key)} earlier={draft.slice(0, i).map((s) => s.key)}
                onChange={(s) => update(i, s)} onRemove={() => setDraft(draft.filter((_, n) => n !== i))} onMove={(by) => move(i, by)} />
            ))}
          </div>
          <div className="mt-5 flex flex-wrap gap-2">
            <Button type="button" variant="secondary" onClick={() => setDraft([...draft, { key: "", channel: "sms", when: "enrolled", hours: 0, body: "" }])}>Add a step</Button>
            <span className="grow" />
            <Button type="button" variant="ghost" onClick={() => { setDraft(null); setNotice(null); }}>Cancel</Button>
            <Button type="submit" busy={busy === "save"}>Save playbook</Button>
          </div>
        </Card>
      </form>
    );
  }

  return (
    <div className="space-y-6">
      {notice && <Alert tone={notice.tone}>{notice.text}</Alert>}
      <Card title={playbook.name} actions={
        <>
          <Badge tone={playbook.active ? "green" : "gray"}>{playbook.active ? "active" : "paused"}</Badge>
          {admin && (
            <>
              <Button size="sm" variant="secondary" busy={busy === "active"} onClick={() => patch("active", { active: !playbook.active },
                playbook.active ? "Playbook paused: no one is enrolled or contacted until you resume it." : "Playbook resumed.")}>
                {playbook.active ? "Pause" : "Resume"}
              </Button>
              <Button size="sm" onClick={() => { setSaved(playbook.steps.map((s) => s.key)); setDraft(playbook.steps); setNotice(null); }}>Edit steps</Button>
            </>
          )}
        </>
      }>
        <p className="mb-4 text-sm text-stone-600">
          {e.active ?? 0} prospects in progress · {e.completed ?? 0} finished · {e.stopped ?? 0} stopped (claimed or closed) · each runs for up to {playbook.max_days} days
        </p>
        <Table head={["Step", "Channel", "When", "Sent", "Skipped", "Retrying", "Failed"]}>
          {playbook.steps.map((step) => {
            const s = stats[step.key];
            return (
              <tr key={step.key}>
                <Td>
                  <div className="font-medium">{step.key}</div>
                  <div className="max-w-48 truncate text-xs text-stone-500 xl:max-w-sm">{step.subject ?? step.title ?? step.body ?? step.script ?? ""}</div>
                </Td>
                <Td><Badge tone={step.channel === "ai_call" ? "blue" : "gray"}>{CHANNELS[step.channel] ?? step.channel}</Badge></Td>
                <Td className="min-w-44 text-stone-600">{trigger(step)}</Td>
                <Td className="tabular-nums">{s?.sent ?? 0}</Td>
                <Td className="tabular-nums">{s?.skipped ?? 0}</Td>
                <Td className="tabular-nums">{s?.retrying ?? 0}</Td>
                <Td className="tabular-nums">{s?.failed ?? 0}</Td>
              </tr>
            );
          })}
        </Table>
      </Card>
    </div>
  );
}

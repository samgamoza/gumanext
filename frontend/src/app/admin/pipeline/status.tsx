"use client";

import { useCallback, useEffect, useState } from "react";
import { useUser } from "@/components/auth-guard";
import { Alert, Badge, Button, Card, Empty } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import type { OutboundStatus } from "@/lib/types";

function Row({ name, ok, state, children }: { name: string; ok: boolean; state: string; children: React.ReactNode }) {
  return (
    <div className="grid gap-x-6 gap-y-1 py-3.5 sm:grid-cols-[12rem_9rem_1fr]">
      <div className="text-sm font-medium">{name}</div>
      <div><Badge tone={ok ? "green" : "gray"}>{state}</Badge></div>
      <div className="text-sm text-stone-600">{children}</div>
    </div>
  );
}

const hour = (h: number) => `${String(h).padStart(2, "0")}:00`;

export function StatusTab() {
  const user = useUser();
  const [status, setStatus] = useState<OutboundStatus | null>(null);
  const [failed, setFailed] = useState(false);
  const [notice, setNotice] = useState<{ tone: "red" | "green"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    api<OutboundStatus>("/pipeline/status").then(setStatus).catch(() => setFailed(true));
  }, []);
  useEffect(load, [load]);

  async function runNow() {
    setBusy(true);
    try {
      const r = await api<{ status: string }>("/pipeline/outbound/run", { body: {} });
      setNotice({ tone: "green", text: r.status === "queued"
        ? "One pass is queued. It runs as soon as a worker is free; reload to see its result."
        : "A pass is already queued or running." });
    } catch (err) {
      setNotice({ tone: "red", text: err instanceof ApiError ? err.message : "The pass could not be queued." });
    } finally {
      setBusy(false);
    }
  }

  if (failed) return <Empty>The status could not be loaded. Reload the page to try again.</Empty>;
  if (!status) return <Empty>Loading…</Empty>;
  const s = status;
  const result = s.last_run_result;
  return (
    <div className="space-y-6">
      {notice && <Alert tone={notice.tone}>{notice.text}</Alert>}
      <Card title="What is switched on" actions={user.role === "admin" && (
        <Button size="sm" variant="secondary" busy={busy} onClick={runNow}>Run one pass now</Button>
      )}>
        <div className="divide-y divide-line">
          <Row name="Automatic outreach" ok={s.engine_enabled} state={s.engine_enabled ? "On" : "Off"}>
            {s.engine_enabled
              ? `Runs about once a minute. Up to ${s.daily_enrollment_limit} new prospects a day, at most ${s.max_touches_per_week} messages a week each, none between ${hour(s.quiet_hours_start)} and ${hour(s.quiet_hours_end)} Philippine time.`
              : "Nothing is sent on its own. Set OUTBOUND_ENGINE_ENABLED=true to start, or run one pass by hand."}
          </Row>
          <Row name="Automatic draft sites" ok={s.auto_compile_enabled} state={s.auto_compile_enabled ? "On" : "Off"}>
            {s.auto_compile_enabled ? "Qualifying businesses get a private draft without anyone asking." : "Drafts are built only when staff queue them (AUTO_COMPILE_ENABLED)."}
          </Row>
          <Row name="Email" ok={s.email_backend === "smtp"} state={s.email_backend === "smtp" ? "Sending" : "Log only"}>
            {s.email_backend === "smtp" ? "Emails go out through your mail server." : "Emails are written to the log, not sent (EMAIL_BACKEND=console)."}
          </Row>
          <Row name="Texts" ok={s.sms_ready} state={s.sms_ready ? "Sending" : "Skipped"}>
            {s.sms_ready
              ? (s.sms_replies_ready ? "Texts go through your SMS gateway, and STOP replies opt people out." : "Texts go through your SMS gateway, but STOP replies cannot reach us yet: set SMS_INBOUND_TOKEN and point the gateway's reply webhook here.")
              : "Text steps are skipped. Set SMS_BACKEND=http and SMS_GATEWAY_URL to send them."}
          </Row>
          <Row name="AI calls" ok={s.dialer.connected} state={s.dialer.provider === "none" ? "Skipped" : s.dialer.connected ? "Connected" : "Not answering"}>
            {s.dialer.provider === "none"
              ? "AI call steps are skipped. Set DIALER_PROVIDER to vicidial or gumadial to hand prospects to a dialer."
              : <>Dialer: {s.dialer.provider}. {s.dialer.detail}{!s.call_results_ready && " Call results cannot reach us yet: set DIALER_INBOUND_TOKEN."}</>}
          </Row>
        </div>
      </Card>
      <Card title="Last pass">
        {s.last_run_at === null ? <Empty>No pass has run yet.</Empty> : (
          <>
            <p className="mb-4 text-sm text-stone-600">
              {new Date(s.last_run_at).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })} · <Badge>{s.last_run_status ?? "unknown"}</Badge>
            </p>
            {result && (
              <dl className="grid grid-cols-2 gap-x-6 gap-y-3 sm:grid-cols-4">
                {Object.entries(result).map(([key, value]) => (
                  <div key={key}>
                    <dt className="text-xs uppercase tracking-wide text-stone-500">{key}</dt>
                    <dd className="text-lg font-semibold tabular-nums">{String(value)}</dd>
                  </div>
                ))}
              </dl>
            )}
          </>
        )}
      </Card>
    </div>
  );
}

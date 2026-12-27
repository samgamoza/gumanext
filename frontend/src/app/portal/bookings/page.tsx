"use client";

import { useCallback, useEffect, useState } from "react";
import { FeatureGate } from "@/components/feature-gate";
import { PageHeader } from "@/components/page-header";
import { usePortalAccess } from "@/components/portal-access";
import { TimePicker } from "@/components/time-picker";
import { SiteWaiting, savedText } from "@/components/site-waiting";
import { Alert, Badge, Button, Card, Empty, Field, Input, Select } from "@/components/ui";
import { ApiError, api, problemMessage } from "@/lib/api";
import { today, zoneLabel, zoneOffsetsDiffer } from "@/lib/time-zones";
import type { Appointment, BookingSettings, BookingStarter } from "@/lib/types";

const DAYS: [string, string][] = [["mon", "Monday"], ["tue", "Tuesday"], ["wed", "Wednesday"], ["thu", "Thursday"],
  ["fri", "Friday"], ["sat", "Saturday"], ["sun", "Sunday"]];
const STATUS_TONE = { pending: "amber", confirmed: "green", cancelled: "gray", completed: "blue", no_show: "red" } as const;

function SettingsCard({ initial, onSaved }: { initial: BookingSettings; onSaved: (s: BookingSettings) => void }) {
  const [s, setS] = useState(initial);
  const [notice, setNotice] = useState<{ tone: "red" | "green"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [starter, setStarter] = useState<BookingStarter | null>(null);
  const empty = initial.services.length === 0;
  useEffect(() => {
    if (empty) api<BookingStarter | null>("/customer/booking/starter").then(setStarter).catch(() => {});
  }, [empty]);

  async function save(next: BookingSettings) {
    // Never moved for the owner: customers were told these times. They decide, knowing what will look different.
    if (initial.upcoming_bookings > 0 && next.timezone !== initial.timezone && zoneOffsetsDiffer(next.timezone, initial.timezone) && !window.confirm(
      `Change the time zone to ${zoneLabel(next.timezone)}? You have ${initial.upcoming_bookings === 1 ? "1 upcoming booking" : `${initial.upcoming_bookings} upcoming bookings`}. We won't move ${initial.upcoming_bookings === 1 ? "it, so its" : "them, so their"} time on this page will look different from what the customer was told. Check with them, and use Change time where needed.`)) return;
    setBusy(true);
    setNotice(null);
    try {
      const saved = await api<BookingSettings>("/customer/booking/settings", { method: "PUT", body: next });
      setS(saved);
      onSaved(saved);
      setNotice({ tone: "green", text: savedText(saved, "Customers can book on your contact page and in the chat.") });
    } catch (e) {
      setNotice({ tone: "red", text: e instanceof ApiError ? e.message : "Save failed" });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card title="Booking settings" actions={
      <label className="flex items-center gap-2 text-sm font-medium">
        <input type="checkbox" className="accent-ube-700" checked={s.enabled} onChange={(e) => save({ ...s, enabled: e.target.checked })} />
        Online booking {s.enabled ? "on" : "off"}
      </label>
    }>
      <div className="grid gap-6">
        {initial.timezone_needs_choice && (
          <Alert tone="amber">{initial.timezone
            ? `Your booking hours run on ${zoneLabel(initial.timezone)}, which isn't used in your country. Choose your time zone and save, so customers book the right times.`
            : "Choose your time zone and save before you turn booking on. Your address could be in more than one."}</Alert>
        )}
        <Field label="Your time zone" hint="Opening hours, booking times and emails all use it. Daylight saving is handled for you.">
          <Select className="w-full sm:w-96" value={s.timezone_choices.includes(s.timezone) ? s.timezone : ""} onChange={(e) => setS({ ...s, timezone: e.target.value || initial.timezone })}>
            {!s.timezone_choices.includes(s.timezone) && <option value="">Choose your time zone</option>}
            {s.timezone_choices.map((z) => <option key={z} value={z}>{zoneLabel(z)}{z === s.timezone_suggested && s.timezone_choices.length > 1 ? ", from your address" : ""}</option>)}
          </Select>
        </Field>
        <div>
          <div className="mb-2 text-sm font-medium">Services customers can book</div>
          <div className="grid gap-2">
            {starter && s.services.length === 0 && (
              <div className="grid justify-items-start gap-2 rounded-lg border border-line bg-stone-50 p-3 text-sm">
                <p className="text-stone-700">Start with services common for a business like yours: {starter.services.map((x) => x.name).join(", ")}. Check the names and times. Nothing is saved until you press Save settings.</p>
                <Button size="sm" variant="secondary" onClick={() => setS({ ...s, services: starter.services, slot_minutes: starter.slot_minutes })}>Fill these in</Button>
              </div>
            )}
            {s.services.map((svc, i) => (
              <div key={i} className="flex flex-wrap gap-2 sm:flex-nowrap">
                <Input className="w-full min-w-0 sm:w-auto sm:flex-1" value={svc.name} placeholder="Service name" onChange={(e) => setS({ ...s, services: s.services.map((x, j) => j === i ? { ...x, name: e.target.value } : x) })} />
                <Select className="w-36" value={svc.duration_minutes} onChange={(e) => setS({ ...s, services: s.services.map((x, j) => j === i ? { ...x, duration_minutes: Number(e.target.value) } : x) })}>
                  {[...new Set([15, 20, 30, 45, 60, 90, 120, 180, svc.duration_minutes])].sort((a, b) => a - b).map((m) => <option key={m} value={m}>{m} min</option>)}
                </Select>
                <Button variant="ghost" onClick={() => setS({ ...s, services: s.services.filter((_, j) => j !== i) })}>Remove</Button>
              </div>
            ))}
            <div><Button size="sm" variant="secondary" onClick={() => setS({ ...s, services: [...s.services, { name: "", duration_minutes: 30 }] })}>Add service</Button></div>
          </div>
        </div>
        <div>
          <div className="mb-2 text-sm font-medium">Opening hours{s.timezone && ` (${zoneLabel(s.timezone)})`}</div>
          <div className="grid gap-2">
            {DAYS.map(([key, label]) => {
              const window = s.weekly_hours[key]?.[0];
              return (
                <div key={key} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 gap-y-1.5 text-sm sm:grid-cols-[110px_auto_minmax(0,1fr)]">
                  <span>{label}</span>
                  <label className="flex items-center gap-1.5 text-stone-600">
                    <input type="checkbox" className="accent-ube-700" checked={Boolean(window)}
                      onChange={(e) => setS({ ...s, weekly_hours: { ...s.weekly_hours, [key]: e.target.checked ? [["09:00", "17:00"]] : [] } })} />
                    Open
                  </label>
                  {window ? (
                    <div className="col-span-2 flex items-center gap-2 sm:col-span-1">
                      <Input type="time" className="min-w-0 flex-1 sm:w-36 sm:flex-none" value={window[0]} onChange={(e) => setS({ ...s, weekly_hours: { ...s.weekly_hours, [key]: [[e.target.value, window[1]]] } })} />
                      <span className="text-stone-500">to</span>
                      <Input type="time" className="min-w-0 flex-1 sm:w-36 sm:flex-none" value={window[1]} onChange={(e) => setS({ ...s, weekly_hours: { ...s.weekly_hours, [key]: [[window[0], e.target.value]] } })} />
                    </div>
                  ) : <span className="col-span-2 text-stone-500 sm:col-span-1">Closed</span>}
                </div>
              );
            })}
          </div>
        </div>
        <div className="grid gap-4 sm:grid-cols-3">
          <Field label="Time slot step">
            <Select value={s.slot_minutes} onChange={(e) => setS({ ...s, slot_minutes: Number(e.target.value) })}>
              {[15, 30, 60].map((m) => <option key={m} value={m}>Every {m} min</option>)}
            </Select>
          </Field>
          <Field label="Minimum notice">
            <Select value={s.lead_time_hours} onChange={(e) => setS({ ...s, lead_time_hours: Number(e.target.value) })}>
              {[0, 1, 2, 4, 12, 24, 48].map((h) => <option key={h} value={h}>{h} hours</option>)}
            </Select>
          </Field>
          <Field label="Confirmation">
            <Select value={s.auto_confirm ? "auto" : "manual"} onChange={(e) => setS({ ...s, auto_confirm: e.target.value === "auto" })}>
              <option value="auto">Confirm by itself</option>
              <option value="manual">I approve each booking</option>
            </Select>
          </Field>
        </div>
        {notice && <Alert tone={notice.tone}>{notice.text}</Alert>}
        <SiteWaiting site={s} canSave />
        <div><Button busy={busy} onClick={() => save(s)}>Save settings</Button></div>
      </div>
    </Card>
  );
}

// Always the business's own clock, which is what the customer was told, wherever this is being read.
const when = (iso: string, timeZone: string) => new Date(iso).toLocaleString([], { timeZone: timeZone || undefined, weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
const STATUS_LABEL = { pending: "waiting for you", confirmed: "confirmed", cancelled: "cancelled", completed: "done", no_show: "didn't come" } as const;
const SOURCE_LABEL = { website: "Booked on your website", chat: "Booked in the chat", phone: "Booked by phone" } as const;

function AppointmentRow({ a, timeZone, onChanged }: { a: Appointment; timeZone: string; onChanged: () => void }) {
  const [moving, setMoving] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState("");
  const past = new Date(a.starts_at).getTime() <= Date.now();
  const open = a.status === "pending" || a.status === "confirmed";

  async function send(path: string, body: unknown = {}) {
    setBusy(path);
    setError("");
    try {
      await api(`/customer/booking/appointments/${a.id}/${path}`, { body });
      setMoving(false);
      onChanged();
    } catch (e) {
      setError(problemMessage(e));
    } finally {
      setBusy(null);
    }
  }

  return (
    <li className="grid gap-3 py-4 text-sm first:pt-0 last:pb-0">
      <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1">
        <div className="min-w-0">
          <p className="font-medium">{when(a.starts_at, timeZone)} · {a.service_name}</p>
          <p>{a.customer_name}</p>
          <p className="flex flex-wrap gap-x-3 text-stone-600">
            {a.customer_phone && <a className="inline-flex min-h-11 items-center underline sm:min-h-0" href={`tel:+${a.customer_phone}`}>+{a.customer_phone}</a>}
            {a.customer_email && <span className="inline-flex min-h-11 items-center break-all sm:min-h-0">{a.customer_email}</span>}
          </p>
          <p className="text-xs text-stone-600">{a.source ? SOURCE_LABEL[a.source] : ""}{a.reschedule_count > 0 && ` · moved ${a.reschedule_count === 1 ? "once" : `${a.reschedule_count} times`}`}</p>
          {a.notes && a.source !== "chat" && <p className="mt-1 text-stone-600">“{a.notes}”</p>}
        </div>
        <Badge tone={STATUS_TONE[a.status]}>{STATUS_LABEL[a.status]}</Badge>
      </div>
      {error && <Alert>{error}</Alert>}
      <div className="flex flex-wrap gap-2">
        {a.status === "pending" && !past && <Button size="sm" busy={busy === "confirm"} onClick={() => send("confirm")}>Approve</Button>}
        {past && (a.status === "confirmed" || a.status === "no_show") && <Button size="sm" busy={busy === "complete"} onClick={() => send("complete")}>They came</Button>}
        {past && (a.status === "confirmed" || a.status === "completed") && <Button size="sm" variant="secondary" busy={busy === "no_show"} onClick={() => send("no_show")}>They didn&apos;t come</Button>}
        {open && !past && <Button size="sm" variant="secondary" aria-expanded={moving} onClick={() => setMoving(!moving)}>{moving ? "Keep this time" : "Change time"}</Button>}
        {open && !past && (
          <Button size="sm" variant="danger" busy={busy === "cancel"} onClick={() => {
            if (window.confirm(`${a.status === "pending" ? "Decline" : "Cancel"} this booking? ${a.customer_email ? "The customer gets an email." : "Please let the customer know."}`)) send("cancel");
          }}>{a.status === "pending" ? "Decline" : "Cancel booking"}</Button>
        )}
      </div>
      {moving && <TimePicker slotsPath={`/customer/booking/appointments/${a.id}/slots`} day={today(timeZone, a.starts_at)} min={today(timeZone)}
        note={`Times are in ${zoneLabel(timeZone)}.`} busy={busy === "reschedule"}
        action="Move booking" onPick={(start) => send("reschedule", { start })} />}
    </li>
  );
}

function Bookings() {
  const { owner } = usePortalAccess();
  const [settings, setSettings] = useState<BookingSettings | null>(null);
  const [appointments, setAppointments] = useState<Appointment[] | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(() => {
    const since = new Date(Date.now() - 30 * 864e5).toISOString();
    api<Appointment[]>(`/customer/booking/appointments?start=${encodeURIComponent(since)}`).then(setAppointments).catch((e) => setError(problemMessage(e)));
  }, []);
  useEffect(() => {
    api<BookingSettings>("/customer/booking/settings").then(setSettings).catch((e) => setError(problemMessage(e)));
    load();
  }, [load]);

  const now = Date.now();
  const future = (a: Appointment) => new Date(a.starts_at).getTime() > now;
  const all = appointments ?? [];
  const lists: { title: string; items: Appointment[]; empty?: string }[] = [
    { title: "Waiting for your approval", items: all.filter((a) => a.status === "pending" && future(a)) },
    { title: "Coming up", items: all.filter((a) => a.status === "confirmed" && future(a)), empty: "No upcoming bookings." },
    { title: "Did they come?", items: all.filter((a) => a.status === "confirmed" && !future(a)) },
    { title: "Last 30 days", items: all.filter((a) => a.status === "completed" || a.status === "no_show").reverse() },
  ];

  return (
    <>
      <PageHeader title="Bookings" description="Times customers asked for on your website, in the chat or by phone." />
      {error && <div className="mb-4"><Alert>{error}</Alert></div>}
      <div className="grid gap-6">
        {settings && !settings.enabled && all.length === 0 && (
          <Alert tone="amber">Online booking is off. {owner ? "Set your services and hours below, then turn it on." : "The owner can turn it on."}</Alert>
        )}
        {appointments && settings && lists.filter((l) => l.items.length > 0 || l.empty).map((l) => (
          <Card key={l.title} waiting={l.title === "Waiting for your approval"} title={l.items.length ? `${l.title} (${l.items.length})` : l.title}>
            {l.items.length === 0 ? <Empty>{l.empty}</Empty>
              : <ul className="divide-y divide-line">{l.items.map((a) => <AppointmentRow key={a.id} a={a} timeZone={settings.timezone} onChanged={load} />)}</ul>}
          </Card>
        ))}
        {settings && owner && <SettingsCard initial={settings} onSaved={setSettings} />}
      </div>
    </>
  );
}

export default function BookingsPage() {
  return <FeatureGate feature="booking"><Bookings /></FeatureGate>;
}

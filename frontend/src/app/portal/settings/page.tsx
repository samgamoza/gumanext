"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { PageHeader } from "@/components/page-header";
import { OwnerOnly, usePortalAccess } from "@/components/portal-access";
import { Alert, Badge, Button, Card, Field, Input } from "@/components/ui";
import { UpgradeButton } from "@/components/upgrade-button";
import { ApiError, api, problemMessage } from "@/lib/api";
import type { Team } from "@/lib/types";

const PAGES: { href: string; title: string; body: string; feature?: string }[] = [
  { href: "/portal/presence", title: "Online presence", body: "A logo, cover photos and ready-to-paste words for Facebook, Google and more." },
  { href: "/portal/domains", title: "Domain & email", body: "Your own web address, and email addresses that match it." },
  { href: "/portal/integrations", title: "Integrations", body: "Connect other tools you use." },
  // Not sold yet: only shown to an owner whose plan has it.
  { href: "/portal/receptionist", title: "Phone receptionist", body: "Answers calls and takes bookings.", feature: "voice_receptionist" },
];

function TeamCard() {
  const { reload } = usePortalAccess();
  const [team, setTeam] = useState<Team | null>(null);
  const [form, setForm] = useState({ name: "", email: "" });
  const [notice, setNotice] = useState<{ tone: "red" | "green"; text: string } | null>(null);
  const [full, setFull] = useState(false);
  const [busy, setBusy] = useState(false);
  const load = useCallback(() => {
    api<Team>("/customer/team").then(setTeam).catch((e) => setNotice({ tone: "red", text: problemMessage(e) }));
  }, []);
  useEffect(load, [load]);

  async function invite(person: { name: string; email: string }) {
    setBusy(true);
    setNotice(null);
    try {
      await api("/customer/team", { body: person });
      setNotice({ tone: "green", text: `We emailed ${person.email} a link to set up their login.` });
      setForm({ name: "", email: "" });
    } catch (e) {
      setFull(e instanceof ApiError && e.code === "plan_upgrade_required");
      setNotice({ tone: "red", text: problemMessage(e) });
    } finally {
      setBusy(false);
      load();
    }
  }

  async function remove(id: string, name: string) {
    if (!window.confirm(`Remove ${name}? They lose access right away.`)) return;
    setNotice(null);
    try {
      await api(`/customer/team/${id}`, { method: "DELETE" });
      setFull(false);
    } catch (e) {
      setNotice({ tone: "red", text: problemMessage(e) });
    }
    load();
  }

  return (
    <Card title="People who help you">
      <div className="grid gap-5">
        <p className="text-sm text-stone-600">
          Give staff their own login to answer inquiries and handle bookings. They can&apos;t change your website, plan or settings.
          {team && ` Your plan includes ${team.seats} staff login${team.seats === 1 ? "" : "s"}.`}
        </p>
        {team && team.members.length > 0 && (
          <ul className="divide-y divide-line border-y border-line">
            {team.members.map((m) => (
              <li key={m.id} className="flex flex-wrap items-center justify-between gap-3 py-3 text-sm">
                <div className="min-w-0"><p className="font-medium">{m.name}</p><p className="break-all text-stone-600">{m.email}</p></div>
                <div className="flex flex-wrap items-center gap-2">
                  {m.accepted_at ? <Badge tone="green">has access</Badge> : (
                    <>
                      <Badge tone="gray">invited</Badge>
                      <Button size="sm" variant="ghost" disabled={busy} onClick={() => invite({ name: m.name, email: m.email })}>Send again</Button>
                    </>
                  )}
                  <Button size="sm" variant="danger" onClick={() => remove(m.id, m.name)}>Remove</Button>
                </div>
              </li>
            ))}
          </ul>
        )}
        <form className="grid gap-3 sm:grid-cols-[1fr_1fr_auto] sm:items-end" onSubmit={(e) => { e.preventDefault(); invite(form); }}>
          <Field label="Name"><Input required maxLength={200} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></Field>
          <Field label="Email"><Input required type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></Field>
          <Button type="submit" busy={busy}>Send invitation</Button>
        </form>
        {notice && <Alert tone={notice.tone}>{notice.text}</Alert>}
        {full && team && team.seats < 10 && (
          <UpgradeButton plan={team.seats < 3 ? "professional" : "business"} label={team.seats < 3 ? "Professional" : "Business"} onUpgraded={() => { setFull(false); setNotice(null); reload(); load(); }} />
        )}
      </div>
    </Card>
  );
}

function SettingsView() {
  const { access } = usePortalAccess();
  return (
    <>
      <PageHeader title="Settings" />
      <div className="grid gap-6">
        <TeamCard />
        <Card title="More settings">
          <ul className="divide-y divide-line">
            {PAGES.filter((p) => !p.feature || access.features[p.feature]).map((p) => (
              <li key={p.href}>
                <Link href={p.href} className="flex min-h-11 items-center justify-between gap-4 py-3 text-sm hover:bg-stone-50">
                  <span><span className="block font-medium">{p.title}</span><span className="text-stone-600">{p.body}</span></span>
                  <span aria-hidden="true">→</span>
                </Link>
              </li>
            ))}
          </ul>
        </Card>
      </div>
    </>
  );
}

export default function SettingsPage() {
  return <OwnerOnly><SettingsView /></OwnerOnly>;
}

"use client";

import { useCallback, useEffect, useState } from "react";
import { useUser } from "@/components/auth-guard";
import { PageHeader } from "@/components/page-header";
import { Alert, Badge, Button, Card, Empty, Field, Input, Select, Table, Td } from "@/components/ui";
import { api, money, problemMessage } from "@/lib/api";
import type { BillingSettings, DiscoveryCampaign } from "@/lib/types";

interface FormState {
  enabled: string[];
  defaultCurrency: string;
  rate: string;
  /** What is typed in each price box, by plan and currency: "499" or "7.50". */
  prices: Record<string, Record<string, string>>;
}

function toForm(s: BillingSettings): FormState {
  return {
    enabled: s.currencies.filter((c) => c.enabled).map((c) => c.code),
    defaultCurrency: s.default_currency,
    rate: String(s.pesos_per_usd),
    prices: Object.fromEntries(s.plans.map((p) => [
      p.code, Object.fromEntries(Object.entries(p.prices).map(([code, cents]) => [code, String(cents / 100)])),
    ])),
  };
}

const cents = (typed: string) => Math.round(Number(typed) * 100);

export default function SettingsPage() {
  const user = useUser();
  const isAdmin = user.role === "admin";
  const [settings, setSettings] = useState<BillingSettings | null>(null);
  const [form, setForm] = useState<FormState | null>(null);
  const [campaigns, setCampaigns] = useState<DiscoveryCampaign[] | null>(null);
  const [notice, setNotice] = useState<{ at: "page" | "save" | "campaigns"; tone: "red" | "green"; text: string } | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const load = useCallback(() => {
    Promise.all([api<BillingSettings>("/billing/settings"), api<DiscoveryCampaign[]>("/discovery/campaigns")])
      .then(([s, c]) => { setSettings(s); setForm(toForm(s)); setCampaigns(c); })
      .catch((err) => setNotice({ at: "page", tone: "red", text: problemMessage(err, "The settings could not be loaded.") }));
  }, []);
  useEffect(() => { if (isAdmin) load(); }, [isAdmin, load]);

  async function run(key: string, at: "save" | "campaigns", fn: () => Promise<string>) {
    setBusy(key);
    setNotice(null);
    try {
      setNotice({ at, tone: "green", text: await fn() });
    } catch (err) {
      setNotice({ at, tone: "red", text: problemMessage(err) });
    } finally {
      setBusy(null);
    }
  }

  if (!isAdmin) {
    return (
      <>
        <PageHeader title="Settings" />
        <Empty>Only admins can change settings.</Empty>
      </>
    );
  }

  const header = <PageHeader title="Settings" description="The currency your plans are priced in, for everyone or for one campaign." />;
  // Next to what was changed: the page is long enough for a message at the top to go unseen.
  const alertAt = (at: "page" | "save" | "campaigns") =>
    notice?.at === at && <div className="mb-4"><Alert tone={notice.tone}>{notice.text}</Alert></div>;
  if (!settings || !form) return <>{header}{alertAt("page") || <Empty>Loading…</Empty>}</>;

  const nameOf = (code: string) => settings.currencies.find((c) => c.code === code)?.name ?? code;
  const saved = toForm(settings);
  const dirty = JSON.stringify(saved) !== JSON.stringify(form);
  const converts = settings.online_payment && settings.currencies.some((c) => !settings.charged_in.includes(c.code));
  const example = settings.plans[0];
  const exampleUsd = example ? cents(form.prices[example.code]?.USD ?? "0") : 0;

  const toggle = (code: string) => {
    const enabled = form.enabled.includes(code) ? form.enabled.filter((c) => c !== code) : [...form.enabled, code];
    // Turning off the default moves it to what is left, so the form never holds an impossible choice.
    setForm({ ...form, enabled, defaultCurrency: enabled.includes(form.defaultCurrency) ? form.defaultCurrency : enabled[0] });
  };

  const save = (e: React.FormEvent) => {
    e.preventDefault();
    run("save", "save", async () => {
      const next = await api<BillingSettings>("/billing/settings", {
        method: "PUT",
        body: {
          enabled: form.enabled, default_currency: form.defaultCurrency, pesos_per_usd: Number(form.rate),
          prices: Object.fromEntries(Object.entries(form.prices).map(([plan, byCurrency]) => [
            plan, Object.fromEntries(Object.entries(byCurrency).map(([code, typed]) => [code, cents(typed)])),
          ])),
        },
      });
      setSettings(next);
      setForm(toForm(next));
      return `Saved. New visitors now see prices in ${nameOf(next.default_currency)}.`;
    });
  };

  return (
    <>
      {header}
      <form onSubmit={save}>
        <Card title="Currency">
          <div className="grid items-start gap-6 lg:grid-cols-3">
            <fieldset>
              <legend className="mb-2 text-sm font-medium">Turned on</legend>
              {settings.currencies.map((c) => {
                const on = form.enabled.includes(c.code);
                const only = on && form.enabled.length === 1;
                return (
                  <label key={c.code} className="flex min-h-9 items-center gap-2 text-sm">
                    <input type="checkbox" className="accent-ube-700" checked={on} disabled={only} onChange={() => toggle(c.code)} />
                    {c.name} ({c.symbol})
                    {only && <span className="text-xs text-stone-500">one must stay on</span>}
                  </label>
                );
              })}
            </fieldset>
            <Field label="Default currency" hint="Shown on the public site and used for revenue totals. Businesses in the Philippines see pesos and the rest see US dollars, while those are turned on.">
              <Select value={form.defaultCurrency} onChange={(e) => setForm({ ...form, defaultCurrency: e.target.value })}>
                {settings.currencies.filter((c) => form.enabled.includes(c.code)).map((c) => <option key={c.code} value={c.code}>{c.name}</option>)}
              </Select>
            </Field>
            <Field label="Pesos per US dollar" hint="Used to charge dollar prices in pesos and to add up revenue. It does not update by itself.">
              <Input type="number" required min={10} max={500} step="0.01" value={form.rate} onChange={(e) => setForm({ ...form, rate: e.target.value })} />
            </Field>
          </div>
        </Card>

        <Card title="Plan prices per month" className="mt-6">
          <Table stack head={["Plan", ...settings.currencies.map((c) => `${c.code}${form.enabled.includes(c.code) ? "" : " (off)"}`)]}>
            {settings.plans.map((p) => (
              <tr key={p.code}>
                <Td className="font-medium">{p.name}</Td>
                {settings.currencies.map((c) => (
                  <Td key={c.code}>
                    <div className="flex items-center gap-1 sm:gap-2">
                      <span aria-hidden className="w-3 text-stone-500">{c.symbol}</span>
                      <Input type="number" required min={0.01} step="0.01" className="w-[4.5rem] tabular-nums sm:w-32" aria-label={`${p.name} price in ${c.name}`}
                        value={form.prices[p.code]?.[c.code] ?? ""}
                        onChange={(e) => setForm({ ...form, prices: { ...form.prices, [p.code]: { ...form.prices[p.code], [c.code]: e.target.value } } })} />
                    </div>
                  </Td>
                ))}
              </tr>
            ))}
          </Table>
          <ul className="mt-4 max-w-prose space-y-1.5 text-sm text-stone-600">
            <li>Customers on a paid plan keep the currency they already pay in. A new price reaches them at their next renewal.</li>
            {converts && exampleUsd > 0 && Number(form.rate) > 0 && (
              <li>
                PayMongo charges in pesos. A {money(exampleUsd, "USD")} plan is charged as {money(Math.round(exampleUsd * Number(form.rate)), "PHP")}, and the owner sees both.
              </li>
            )}
          </ul>
          <div className="mt-5">{alertAt("save")}</div>
          <div className="flex flex-wrap items-center gap-3">
            <Button type="submit" busy={busy === "save"} disabled={!dirty}>Save</Button>
            {dirty && <Button type="button" variant="secondary" onClick={() => setForm(saved)}>Undo changes</Button>}
          </div>
        </Card>
      </form>

      <Card title="Currency by campaign" className="mt-6">
        <p className="mb-4 max-w-prose text-sm text-stone-600">
          Applies to every business the campaign has found or will find: the claim page assistant and the owner&apos;s portal quote prices in it.
          Saved as soon as you choose.
        </p>
        {alertAt("campaigns")}
        {!campaigns?.length ? <Empty>No campaigns yet. Create one in Discovery.</Empty> : (
          <Table stack head={["Campaign", "Country", "Currency"]}>
            {campaigns.map((c) => {
              const off = c.currency !== null && !settings.currencies.find((x) => x.code === c.currency)?.enabled;
              return (
                <tr key={c.id}>
                  <Td className="font-medium">{c.name}</Td>
                  <Td><Badge tone="gray">{c.country}</Badge></Td>
                  <Td>
                    <Select aria-label={`Currency of ${c.name}`} className="w-64 max-w-full" value={c.currency ?? ""} disabled={busy === c.id}
                      onChange={(e) => run(c.id, "campaigns", async () => {
                        const next = await api<DiscoveryCampaign>(`/discovery/campaigns/${c.id}/currency`, { method: "PUT", body: { currency: e.target.value || null } });
                        setCampaigns((all) => all?.map((x) => (x.id === next.id ? next : x)) ?? null);
                        return next.currency ? `“${next.name}” now uses ${nameOf(next.currency)}.` : `“${next.name}” now follows the default currency.`;
                      })}>
                      <option value="">Default ({nameOf(c.country === "PH" ? settings.home_currency : settings.abroad_currency)})</option>
                      {settings.currencies.filter((x) => x.enabled).map((x) => <option key={x.code} value={x.code}>{x.name}</option>)}
                      {off && <option value={c.currency!}>{nameOf(c.currency!)} (off, using the default)</option>}
                    </Select>
                  </Td>
                </tr>
              );
            })}
          </Table>
        )}
      </Card>
    </>
  );
}

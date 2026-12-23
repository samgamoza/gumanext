"use client";

import { useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";
import { useUser } from "@/components/auth-guard";
import { PageHeader } from "@/components/page-header";
import { Alert, Badge, Button, Card, Field, Input, Select, Textarea, cx } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import type { CampaignCountry, ContactChannel, ContactRule, ContactRuleKind } from "@/lib/types";

const CHANNEL: Record<ContactChannel, { name: string; note: string }> = {
  email: { name: "Email", note: "Messages to the address on record." },
  sms: { name: "Text message", note: "Texts to a mobile number." },
  human_call: { name: "Call by a person", note: "Someone on the team phones." },
  ai_call: { name: "Call by an AI agent", note: "An automated call in law." },
};
const SUBJECT: Record<ContactRule["subject"], string> = {
  company: "Companies",
  sole_trader: "Sole traders and unknown",
};
const RULE: Record<ContactRuleKind, { label: string; tone: "green" | "amber" | "red" }> = {
  allowed: { label: "Allowed", tone: "green" },
  consent_required: { label: "Needs consent", tone: "amber" },
  blocked: { label: "Not used", tone: "red" },
};

type Draft = { rule: ContactRuleKind; screening: string; note: string; source_url: string };
const draftOf = (r: ContactRule): Draft => ({
  rule: r.locked ? "consent_required" : r.rule, screening: r.screening ?? "", note: r.note ?? "", source_url: r.source_url ?? "",
});

function RuleEditor({ rule, onSaved }: { rule: ContactRule; onSaved: (r: ContactRule) => void }) {
  const [draft, setDraft] = useState<Draft>(() => draftOf(rule));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      onSaved(await api<ContactRule>(`/compliance/contact-rules/${rule.country}/${rule.channel}/${rule.subject}`, {
        method: "PUT",
        body: { rule: draft.rule, screening: draft.screening.trim() || null, note: draft.note.trim() || null, source_url: draft.source_url.trim() || null },
      }));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't save the rule");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={save} className="mt-3 grid gap-3 border-t border-line pt-3">
      <Field label="Rule" hint={rule.locked ? "The law here always requires prior consent for this kind of call. This can't be relaxed." : undefined}>
        <Select value={draft.rule} disabled={rule.locked} onChange={(e) => setDraft({ ...draft, rule: e.target.value as ContactRuleKind })}>
          {(Object.keys(RULE) as ContactRuleKind[]).map((k) => <option key={k} value={k}>{RULE[k].label}</option>)}
        </Select>
      </Field>
      <Field label="Register to screen against first" hint="A do-not-call list, for example. Load its numbers into Do-not-contact before contacting anyone.">
        <Input value={draft.screening} onChange={(e) => setDraft({ ...draft, screening: e.target.value })} />
      </Field>
      <Field label="Why" hint="What the law says, and who checked it.">
        <Textarea rows={2} value={draft.note} onChange={(e) => setDraft({ ...draft, note: e.target.value })} />
      </Field>
      <Field label="Source (link)">
        <Input type="url" value={draft.source_url} onChange={(e) => setDraft({ ...draft, source_url: e.target.value })} placeholder="https://" />
      </Field>
      <Alert>{error}</Alert>
      <div><Button type="submit" size="sm" busy={busy}>{rule.reviewed ? "Save changes" : "Mark as reviewed"}</Button></div>
    </form>
  );
}

function RuleRow({ rule, canEdit, onSaved }: { rule: ContactRule; canEdit: boolean; onSaved: (r: ContactRule) => void }) {
  const [open, setOpen] = useState(false);
  return (
    <li className="py-3.5">
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <div className="min-w-0">
          <div className="font-medium">{SUBJECT[rule.subject]}</div>
          <div className="mt-1 flex flex-wrap items-center gap-1.5">
            <Badge tone={RULE[rule.effective].tone}>{RULE[rule.effective].label}</Badge>
            {rule.reviewed ? <Badge tone="gray">reviewed</Badge> : <Badge tone="amber">not reviewed</Badge>}
            {rule.locked && <Badge tone="gray">fixed by law</Badge>}
          </div>
        </div>
        {canEdit && <Button size="sm" variant="secondary" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? "Close" : rule.reviewed ? "Change" : "Review"}</Button>}
      </div>
      {!rule.reviewed && rule.suggested && rule.note && (
        <p className="mt-2 max-w-3xl text-sm text-stone-600">Suggested: {RULE[rule.rule].label.toLowerCase()}. {rule.note}</p>
      )}
      {rule.reviewed && rule.note && <p className="mt-2 max-w-3xl text-sm text-stone-600">{rule.note}</p>}
      {rule.screening && <p className="mt-1 text-sm text-stone-600">Screen first: {rule.screening}</p>}
      {open && <RuleEditor rule={rule} onSaved={(r) => { onSaved(r); setOpen(false); }} />}
    </li>
  );
}

function ContactRules() {
  const user = useUser();
  const params = useSearchParams();
  const [countries, setCountries] = useState<CampaignCountry[]>([]);
  const [code, setCode] = useState(params.get("country")?.toUpperCase() ?? "DE");
  const [rules, setRules] = useState<ContactRule[] | null>(null);
  const [error, setError] = useState("");

  const loadCountries = useCallback(() => api<CampaignCountry[]>("/discovery/countries").then(setCountries), []);
  useEffect(() => { loadCountries(); }, [loadCountries]);
  useEffect(() => {
    setRules(null);
    setError("");
    api<ContactRule[]>(`/compliance/contact-rules/${code}`).then(setRules)
      .catch((err) => setError(err instanceof ApiError ? err.message : "Couldn't load the rules"));
  }, [code]);

  const country = countries.find((c) => c.code === code);
  const channels = Object.keys(CHANNEL) as ContactChannel[];

  return (
    <>
      <PageHeader title="Contact rules"
        description="How businesses in each country may be contacted. Every email, text and call checks these rules before it goes out." />
      <Card className="mb-6">
        <div className="grid gap-4 md:grid-cols-[18rem_1fr] md:items-start">
          <Field label="Country">
            <Select value={code} onChange={(e) => setCode(e.target.value)}>
              {countries.map((c) => <option key={c.code} value={c.code}>{c.name}</option>)}
            </Select>
          </Field>
          {country && (
            <div className="text-sm text-stone-700">
              {country.needs_review ? (
                <>
                  <p>
                    <span className="font-medium text-ink">{country.rules_reviewed} of {country.rules_total} rules reviewed.</span>{" "}
                    Until a rule is reviewed, its channel waits for the business&apos;s consent. Consent is recorded when a business asks on a
                    call to be called back, asks for the link by text or email, or agrees to an AI call.
                  </p>
                  <p className="mt-2 text-stone-600">
                    The suggestions are a starting point, not legal advice. Check each one with a lawyer who knows {country.name}&apos;s
                    rules before marking it reviewed.
                  </p>
                  {country.ai_calls === "landline" && (
                    <p className="mt-2 text-stone-600">
                      AI calls without consent reach only numbers confirmed as business landlines in the last two weeks, never mobiles,
                      homes or health care.{" "}
                      {country.line_lookup ? "Numbers are checked just before a call; each check is billed." : (
                        <span className="font-medium text-ink">No number lookup service is set up, so no AI call goes out without consent.</span>
                      )}
                    </p>
                  )}
                </>
              ) : (
                <>
                  <p>
                    <span className="font-medium text-ink">Texts wait for the business&apos;s consent</span> until an admin reviews the text
                    message rules below. Check them with a lawyer first: promotional texts appear to need written consent.
                  </p>
                  <p className="mt-2 text-stone-600">Emails and calls work as they always have, unless you record a rule for them here.</p>
                </>
              )}
            </div>
          )}
        </div>
      </Card>
      <Alert>{error}</Alert>
      {rules && (
        <div className="grid gap-6 lg:grid-cols-2">
          {channels.map((channel) => (
            <Card key={channel} title={<span className={cx("flex flex-col gap-0.5")}><span>{CHANNEL[channel].name}</span>
              <span className="text-xs font-normal text-stone-600">{CHANNEL[channel].note}</span></span>}>
              <ul className="-my-3.5 divide-y divide-line">
                {rules.filter((r) => r.channel === channel).map((r) => (
                  <RuleRow key={`${r.country}-${r.channel}-${r.subject}-${r.reviewed_at}`} rule={r} canEdit={user.role === "admin"}
                    onSaved={(saved) => {
                      setRules((all) => all!.map((x) => (x.channel === saved.channel && x.subject === saved.subject ? saved : x)));
                      loadCountries();
                    }} />
                ))}
              </ul>
            </Card>
          ))}
        </div>
      )}
    </>
  );
}

export default function ContactRulesPage() {
  return <Suspense><ContactRules /></Suspense>;
}

"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { useUser } from "@/components/auth-guard";
import { PageHeader } from "@/components/page-header";
import { Alert, Badge, Button, Card, Empty, Field, Input, Select, Table, Td } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import type { CampaignCountry } from "@/lib/types";

type Row = { line: number; name: string; place: string | null; [key: string]: unknown };
type Sample = {
  rows: Row[]; columns: Record<string, string>; cities: { city: string; rows: number }[];
  without_city: number; skipped: number; duplicates: number; truncated: boolean;
};
type Comparison = "same" | "different" | "vendor_only" | "overture_only" | "neither" | null;
type Result = {
  line: number; name: string; place: string | null; status: "found" | "new" | "unchecked"; reason?: string | null;
  overture_name: string | null; phone: Comparison; email: Comparison;
  vendor_phone: string | null; overture_phone: string | null; vendor_email: string | null; overture_email: string | null;
  problems: string[]; adds: boolean;
};
type Contacts = { vendor: number; overture: number; added: number; same: number; different: number };
type Summary = {
  checked: number; unchecked: number; score: number; score_low: number; score_high: number;
  verdict: "too_small" | "worth_it" | "mixed" | "little"; adds: number; new_businesses: number;
  phone: Contacts; email: Contacts; unusable: number; cost_per_added: number | null;
};

const MAX_CITIES = 15; // each one takes 10 to 40 seconds
const VERDICT: Record<Summary["verdict"], { title: string; tone: "green" | "amber" | "red" | "gray"; text: string }> = {
  worth_it: { title: "Adds a lot", tone: "green", text: "At least half of what you'd buy would likely bring contacts you don't have for free." },
  mixed: { title: "Mixed", tone: "amber", text: "Some of it would be new to you. Weigh the cost for each new contact below." },
  little: { title: "Adds little", tone: "red", text: "Most of what you'd pay for is already free in Overture." },
  too_small: { title: "Too few to judge", tone: "gray", text: "Ask the vendor for at least 30 businesses in full, ideally 100, in the cities and trades you'd buy." },
};

const notChecked = (row: Row, reason: string): Result => ({
  line: row.line, name: row.name, place: row.place, status: "unchecked", reason, overture_name: null, phone: null, email: null,
  vendor_phone: (row.phone as string) ?? null, overture_phone: null, vendor_email: (row.email as string) ?? null, overture_email: null,
  problems: (row.problems as string[]) ?? [], adds: false,
});
const message = (err: unknown) => (err instanceof ApiError ? err.message : "Couldn't reach the server");
const count = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;
const share = (n: number, of: number) => (of ? `${Math.round((n / of) * 100)}%` : "—");

function Contact({ kind, value }: { kind: "phone" | "email"; value: Result }) {
  const state = value[kind];
  const show = (v: string | null) => (v ? (kind === "phone" ? `+${v}` : v) : "—");
  if (state === null || state === "neither") return <span className="text-stone-500">—</span>;
  const vendor = value[`vendor_${kind}`];
  const free = value[`overture_${kind}`];
  return (
    <div className="space-y-0.5 text-xs">
      {state === "same" && <div>{show(vendor)} <span className="text-stone-600">(same)</span></div>}
      {state === "vendor_only" && <div>{show(vendor)} <Badge tone="green">new</Badge></div>}
      {state === "overture_only" && <div className="text-stone-600">{show(free)} (only in Overture)</div>}
      {state === "different" && <><div>{show(vendor)} <Badge tone="amber">differs</Badge></div><div className="text-stone-600">{show(free)} in Overture</div></>}
    </div>
  );
}

export default function VendorCheckPage() {
  const user = useUser();
  const [countries, setCountries] = useState<CampaignCountry[]>([]);
  const [country, setCountry] = useState("US");
  const [price, setPrice] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [sample, setSample] = useState<Sample | null>(null);
  const [results, setResults] = useState<Result[]>([]);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [progress, setProgress] = useState<{ done: number; total: number; city: string } | null>(null);
  const [error, setError] = useState("");
  const stop = useRef(false);

  useEffect(() => { api<CampaignCountry[]>("/discovery/countries").then(setCountries); }, []);
  useEffect(() => () => { stop.current = true; }, []); // leaving the page ends the run

  async function check(e: React.FormEvent) {
    e.preventDefault();
    if (!file) return;
    stop.current = false;
    setError(""); setSummary(null); setResults([]); setSample(null);
    setProgress({ done: 0, total: 1, city: "Reading the file" });
    try {
      const form = new FormData();
      form.append("file", file);
      form.append("country", country);
      const read = await api<Sample>("/discovery/vendor-check/sample", { form });
      setSample(read);
      const chosen = read.cities.slice(0, MAX_CITIES);
      const all: Result[] = [];
      for (const [index, group] of chosen.entries()) {
        const rows = read.rows.filter((r) => r.place === group.city);
        if (stop.current) { all.push(...rows.map((r) => notChecked(r, "Stopped before this city."))); continue; }
        setProgress({ done: index, total: chosen.length, city: group.city });
        try {
          const got = await api<{ results: Result[] }>("/discovery/vendor-check/city", { body: { country, city: group.city, rows } });
          all.push(...got.results);
        } catch (err) { // one city's failure must not lose the others
          all.push(...rows.map((r) => notChecked(r, message(err))));
        }
        setResults([...all]);
      }
      const names = new Set(chosen.map((c) => c.city));
      all.push(...read.rows.filter((r) => !r.place || !names.has(r.place))
        .map((r) => notChecked(r, r.place ? `Only the ${MAX_CITIES} cities with the most businesses are checked.` : "No city in the file.")));
      all.sort((a, b) => a.line - b.line);
      setResults(all);
      setSummary(await api<Summary>("/discovery/vendor-check/summary", { body: { results: all, price_per_record: price ? Number(price) : null } }));
    } catch (err) {
      setError(message(err));
    } finally {
      setProgress(null);
    }
  }

  const verdict = summary && (summary.checked ? VERDICT[summary.verdict] : null);
  const differing = results.filter((r) => r.phone === "different").length;

  return (
    <>
      <PageHeader title="Check a data vendor"
        description="Compare a vendor's sample with Overture, which you already have for free, before you pay for anything."
        actions={<Link href="/admin/discovery" className="inline-flex h-10 items-center rounded-lg px-3 text-sm font-medium text-brand-700 underline underline-offset-2 max-sm:h-11">Back to Discovery</Link>} />
      {error && <div className="mb-4"><Alert tone="red">{error}</Alert></div>}

      <Card title="The vendor's sample" className="mb-6">
        <form onSubmit={check} className="grid items-start gap-5 lg:grid-cols-3">
          <Field label="Sample file" hint="CSV, up to 500 businesses. The first line needs headings such as Company name, City, Phone and Email.">
            <Input type="file" accept=".csv,.txt,text/csv" required onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
          </Field>
          <Field label="Country" hint="One country per file.">
            <Select value={country} onChange={(e) => setCountry(e.target.value)}>
              {countries.map((c) => <option key={c.code} value={c.code}>{c.name}</option>)}
            </Select>
          </Field>
          <Field label="Price per business (optional)" hint="In any currency. Shows what each new contact would really cost.">
            <Input type="number" min="0.001" step="any" inputMode="decimal" value={price} onChange={(e) => setPrice(e.target.value)} placeholder="0.39" />
          </Field>
          <div className="flex flex-wrap items-center gap-3 lg:col-span-3">
            <Button type="submit" busy={Boolean(progress)} disabled={!file || user.role === "readonly"}>Compare with Overture</Button>
            {progress && <Button type="button" variant="secondary" onClick={() => { stop.current = true; }}>Stop</Button>}
            <span role="status" className="text-sm text-stone-600">
              {progress ? `${progress.city}${sample ? ` (city ${progress.done + 1} of ${progress.total}, up to 40 seconds each)` : "…"}`
                : "The file is only read for this comparison. It isn't saved."}
            </span>
          </div>
        </form>
      </Card>

      {summary && (
        <Card title="Result" className="mb-6">
          {verdict ? (
            <>
              <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
                <span className="text-4xl font-semibold tabular-nums">{summary.score}%</span>
                <Badge tone={verdict.tone}>{verdict.title}</Badge>
              </div>
              <p className="mt-2 max-w-3xl text-sm text-stone-700">
                {summary.adds} of {summary.checked} businesses came with a phone or email that Overture doesn&apos;t have.{" "}
                For everything you&apos;d buy, expect between {summary.score_low}% and {summary.score_high}%. {verdict.text}
              </p>
              {summary.cost_per_added !== null && (
                <p className="mt-2 text-sm font-medium">Each business with a new contact would cost about {summary.cost_per_added.toFixed(2)}, not {Number(price).toFixed(2)}.</p>
              )}
              <div className="mt-5">
                <Table head={["", "In the sample", "Free in Overture", "New to you", "Disagree"]}>
                  {(["phone", "email"] as const).map((k) => (
                    <tr key={k}>
                      <Td className="font-medium">{k === "phone" ? "Phone number" : "Email"}</Td>
                      <Td className="tabular-nums">{summary[k].vendor} ({share(summary[k].vendor, summary.checked)})</Td>
                      <Td className="tabular-nums">{summary[k].overture} ({share(summary[k].overture, summary.checked)})</Td>
                      <Td className="tabular-nums">{summary[k].added}</Td>
                      <Td className="tabular-nums">{summary[k].different}</Td>
                    </tr>
                  ))}
                </Table>
              </div>
            </>
          ) : <p className="text-sm text-stone-700">None of these businesses could be checked. The reasons are in the list below.</p>}
          <ul className="mt-4 list-disc space-y-1 pl-5 text-sm text-stone-700">
            {summary.new_businesses > 0 && <li>{count(summary.new_businesses, "business isn't", "businesses aren't")} in Overture at all. Look some up: they may be new to you, closed, or listed under another name.</li>}
            {differing > 0 && <li>{count(differing, "phone number differs", "phone numbers differ")} from Overture&apos;s. Call to see which side is right.</li>}
            {summary.unusable > 0 && <li>{count(summary.unusable, "business has", "businesses have")} a hidden or invalid phone or email.</li>}
            {summary.unchecked > 0 && <li>{count(summary.unchecked, "business wasn't checked and doesn't", "businesses weren't checked and don't")} count towards the score.</li>}
            {sample && sample.duplicates > 0 && <li>{count(sample.duplicates, "duplicate in the file was", "duplicates in the file were")} ignored.</li>}
            {sample?.truncated && <li>Only the first 500 businesses were read.</li>}
            <li>Bought contacts don&apos;t come with consent: the same <Link href={`/admin/contact-rules?country=${country}`} className="font-medium text-brand-700 underline underline-offset-2">contact rules</Link> apply.</li>
          </ul>
        </Card>
      )}

      {(results.length > 0 || summary) && (
        <Card title="Business by business">
          {results.length === 0 ? <Empty>Nothing to show.</Empty> : (
            <Table head={["Vendor's listing", "In Overture", "Phone", "Email"]}>
              {results.map((r) => (
                <tr key={r.line}>
                  <Td><div className="font-medium">{r.name}</div><div className="text-xs text-stone-600">{r.place ?? "No city"}</div></Td>
                  <Td className="text-sm">
                    {r.status === "found" ? r.overture_name : r.status === "new" ? <Badge tone="blue">not listed</Badge>
                      : <><Badge tone="gray">not checked</Badge><div className="mt-1 max-w-xs text-xs text-stone-600">{r.reason}</div></>}
                  </Td>
                  <Td><Contact kind="phone" value={r} /></Td>
                  <Td><Contact kind="email" value={r} /></Td>
                </tr>
              ))}
            </Table>
          )}
        </Card>
      )}
    </>
  );
}

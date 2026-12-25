"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { PageHeader } from "@/components/page-header";
import { Alert, Badge, Button, Card, Empty, Input, Select, Stat, Table, Td, cx } from "@/components/ui";
import { ApiError, api, problemMessage } from "@/lib/api";
import type { AdminTaxonomyNode, ClassificationFeedbackItem, TaxonomyOverview } from "@/lib/types";

const INDUSTRIES = ["construction", "plumbing", "electrical", "restaurant", "medical_clinic", "dental", "legal",
  "accounting", "education", "beauty", "resort", "retail", "auto_repair", "general"];
const PAGE_ROLES = ["home", "about", "services", "gallery", "faq", "contact"];
const FEEDBACK_LABEL: Record<string, string> = {
  seller_confirmed: "Kept our suggestion", seller_corrected: "Seller chose another",
  staff_corrected: "Staff corrected", report: "Seller says none fit",
};

function errorText(err: unknown): string {
  if (err instanceof ApiError && err.status === 403) return "Only admins can change the taxonomy.";
  return problemMessage(err);
}

export default function TaxonomyPage() {
  const [overview, setOverview] = useState<TaxonomyOverview | null>(null);
  const [nodes, setNodes] = useState<AdminTaxonomyNode[] | null>(null);
  const [tab, setTab] = useState<"categories" | "feedback">("categories");
  const [q, setQ] = useState("");
  const [selected, setSelected] = useState<string | null>(null);
  const [notice, setNotice] = useState<{ tone: "red" | "green"; text: string } | null>(null);

  const load = useCallback(() => {
    api<TaxonomyOverview>("/admin/taxonomy/overview").then(setOverview).catch((e) => setNotice({ tone: "red", text: errorText(e) }));
    api<AdminTaxonomyNode[]>("/admin/taxonomy/nodes").then(setNodes).catch((e) => setNotice({ tone: "red", text: errorText(e) }));
  }, []);
  useEffect(load, [load]);

  const depth = useMemo(() => {
    const byKey = Object.fromEntries((nodes ?? []).map((n) => [n.key, n]));
    return (n: AdminTaxonomyNode) => { let d = 0; let p = n.parent_key; while (p && byKey[p]) { d++; p = byKey[p].parent_key; } return d; };
  }, [nodes]);

  const shown = (nodes ?? []).filter((n) => {
    const term = q.trim().toLowerCase();
    if (!term) return true;
    return n.key.includes(term) || n.name.toLowerCase().includes(term) || n.seller_name.toLowerCase().includes(term)
      || n.aliases.some((a) => a.term.includes(term));
  });
  const current = nodes?.find((n) => n.key === selected) ?? null;

  function replace(updated: AdminTaxonomyNode) {
    setNodes((list) => list?.map((n) => (n.key === updated.key ? updated : n)) ?? null);
  }

  return (
    <>
      <PageHeader title="Business taxonomy"
        description="The categories sellers choose from, the words that find them, and the website each one gets. Categories are never deleted: switch one off and businesses keep their history." />
      {notice && <div className="mb-4"><Alert tone={notice.tone}>{notice.text}</Alert></div>}

      {overview && (
        <div className="mb-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Stat label="Categories" value={`${overview.active_categories} of ${overview.categories}`} hint="active" />
          <Stat label="Words that find them" value={overview.terms} />
          <Stat label="Businesses classified" value={overview.classified_businesses} hint={`${overview.confirmed_businesses} confirmed by an owner or staff`} />
          <Stat label="Sellers kept our suggestion"
            value={overview.seller_kept_suggestion === null ? "No data yet" : `${Math.round(overview.seller_kept_suggestion * 100)}%`}
            hint={`${overview.unreviewed_feedback} corrections to review`} />
        </div>
      )}
      {overview && (
        <p className="mb-6 text-sm text-stone-600">
          Official codes: {overview.code_sets.length === 0
            ? "none imported yet. Import a standard from its publisher's file with python -m app.cli taxonomy-import-codes (docs/TAXONOMY.md)."
            : overview.code_sets.map((s) => `${s.system} ${s.revision} (${s.codes} codes)`).join(", ") + `; ${overview.mappings} mapped to categories.`}
        </p>
      )}

      <div role="tablist" className="mb-4 flex gap-1">
        {(["categories", "feedback"] as const).map((t) => (
          <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)}
            className={cx("h-9 rounded-lg px-3 text-sm font-medium", tab === t ? "bg-ink text-white" : "text-stone-700 hover:bg-stone-100")}>
            {t === "categories" ? "Categories" : `Corrections${overview?.unreviewed_feedback ? ` (${overview.unreviewed_feedback})` : ""}`}
          </button>
        ))}
      </div>

      {tab === "feedback" ? <Feedback onReviewed={load} /> : (
        <div className="grid gap-4 lg:grid-cols-[minmax(0,22rem)_minmax(0,1fr)]">
          <Card title="Categories">
            <Input type="search" placeholder="Search names and words" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search categories" />
            {nodes === null ? <div className="mt-3 h-40 animate-pulse rounded-lg bg-stone-100" /> : (
              <ul className="mt-3 max-h-[36rem] overflow-y-auto">
                {shown.map((n) => (
                  <li key={n.key}>
                    <button onClick={() => setSelected(n.key)} aria-current={selected === n.key}
                      style={{ paddingLeft: `${0.5 + (q ? 0 : depth(n)) * 1}rem` }}
                      className={cx("flex w-full items-center justify-between gap-2 rounded-md py-1.5 pr-2 text-left text-sm",
                        selected === n.key ? "bg-ube-50 text-ube-900" : "hover:bg-stone-50", !n.is_active && "text-stone-500 line-through")}>
                      <span className="truncate">{n.seller_name}</span>
                      <span className="shrink-0 text-xs text-stone-500">{n.businesses || ""}</span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </Card>
          {current ? <NodeEditor key={current.key} node={current} onSaved={(n) => { replace(n); setNotice({ tone: "green", text: "Saved." }); }}
            onError={(text) => setNotice({ tone: "red", text })} /> : <Card><Empty>Choose a category to see and edit it.</Empty></Card>}
        </div>
      )}
    </>
  );
}

function NodeEditor({ node, onSaved, onError }: {
  node: AdminTaxonomyNode; onSaved: (n: AdminTaxonomyNode) => void; onError: (text: string) => void;
}) {
  const [draft, setDraft] = useState({ name: node.name, seller_name: node.seller_name, description: node.description, industry_key: node.industry_key });
  const [pages, setPages] = useState<[string, string][]>((node.website?.pages ?? []).map((p) => [p.role, p.title]));
  const [term, setTerm] = useState({ term: "", kind: "term", language: "", country: "" });
  const [busy, setBusy] = useState<string | null>(null);

  async function save(path: string, body: unknown, method = "PATCH", label = "save") {
    setBusy(label);
    try {
      onSaved(await api<AdminTaxonomyNode>(path, { method, body }));
    } catch (err) {
      onError(errorText(err));
    } finally {
      setBusy(null);
    }
  }

  const changed = draft.name !== node.name || draft.seller_name !== node.seller_name || draft.description !== node.description
    || draft.industry_key !== node.industry_key;

  return (
    <div className="grid gap-4">
      <Card title={node.seller_name} actions={
        <div className="flex items-center gap-2">
          <Badge tone={node.is_active ? "green" : "gray"}>{node.is_active ? "Active" : "Off"}</Badge>
          <span className="text-xs text-stone-500">revision {node.revision} · {node.source}</span>
        </div>}>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="grid gap-1 text-sm">Seller-facing name
            <Input value={draft.seller_name} onChange={(e) => setDraft({ ...draft, seller_name: e.target.value })} /></label>
          <label className="grid gap-1 text-sm">Canonical name
            <Input value={draft.name} onChange={(e) => setDraft({ ...draft, name: e.target.value })} /></label>
          <label className="grid gap-1 text-sm sm:col-span-2">Description
            <Input value={draft.description} onChange={(e) => setDraft({ ...draft, description: e.target.value })} /></label>
          <label className="grid gap-1 text-sm">Site industry (copy, template, photographs)
            <Select value={draft.industry_key} onChange={(e) => setDraft({ ...draft, industry_key: e.target.value })}>
              {INDUSTRIES.map((i) => <option key={i} value={i}>{i}</option>)}
            </Select></label>
          <div className="grid gap-1 text-sm">Key<code className="rounded bg-stone-100 px-2 py-2 text-xs">{node.key}</code></div>
        </div>
        <div className="mt-4 flex flex-wrap gap-2">
          <Button disabled={!changed} busy={busy === "save"} onClick={() => save(`/admin/taxonomy/nodes/${node.key}`, draft)}>Save</Button>
          <Button variant={node.is_active ? "danger" : "secondary"} busy={busy === "active"}
            onClick={() => save(`/admin/taxonomy/nodes/${node.key}`, { is_active: !node.is_active }, "PATCH", "active")}>
            {node.is_active ? "Switch off" : "Switch on"}
          </Button>
        </div>
        <p className="mt-3 text-sm text-stone-600">{node.businesses} businesses use this category.</p>
      </Card>

      <Card title={`Words that find it (${node.aliases.length})`}>
        <ul className="flex flex-wrap gap-1.5">
          {node.aliases.map((a) => (
            <li key={a.term} className="inline-flex items-center gap-1 rounded-full bg-stone-100 py-0.5 pl-2.5 pr-0.5 text-sm">
              {a.term}
              {(a.kind !== "term" || a.language || a.country) && (
                <span className="text-xs text-stone-500">{[a.kind !== "term" && a.kind, a.language, a.country].filter(Boolean).join(" ")}</span>
              )}
              <button aria-label={`Remove ${a.term}`} disabled={busy !== null}
                onClick={() => save(`/admin/taxonomy/nodes/${node.key}/aliases/${encodeURIComponent(a.term)}`, undefined, "DELETE", `rm:${a.term}`)}
                className="grid size-6 place-items-center rounded-full text-stone-500 hover:bg-stone-200">×</button>
            </li>
          ))}
        </ul>
        <form className="mt-3 grid gap-2 sm:grid-cols-[1fr_auto_auto_auto_auto]"
          onSubmit={(e) => {
            e.preventDefault();
            if (!term.term.trim()) return;
            void save(`/admin/taxonomy/nodes/${node.key}/aliases`, {
              term: term.term, kind: term.kind, language: term.language || null, country: term.country || null }, "POST", "alias")
              .then(() => setTerm({ ...term, term: "" }));
          }}>
          <Input placeholder="New word or phrase" value={term.term} onChange={(e) => setTerm({ ...term, term: e.target.value })} aria-label="New word or phrase" />
          <Select value={term.kind} onChange={(e) => setTerm({ ...term, kind: e.target.value })} aria-label="Kind">
            <option value="term">Specific</option><option value="broad">Broad (counts half)</option><option value="local">Regional</option>
          </Select>
          <Input placeholder="Language" className="w-28" value={term.language} onChange={(e) => setTerm({ ...term, language: e.target.value })} aria-label="Language" />
          <Input placeholder="Country" className="w-24" maxLength={2} value={term.country} onChange={(e) => setTerm({ ...term, country: e.target.value.toUpperCase() })} aria-label="Country" />
          <Button type="submit" busy={busy === "alias"}>Add</Button>
        </form>
        <p className="mt-2 text-xs text-stone-500">A specific word should belong to one category. Words shared by many trades (&ldquo;repair shop&rdquo;) are broad.</p>
      </Card>

      <Card title="Website pages" actions={!node.has_own_website_plan && node.website ? <span className="text-xs text-stone-500">from its parent</span> : undefined}>
        {pages.length === 0 ? <Empty>No page plan: sites use their template&apos;s pages.</Empty> : (
          <ol className="grid gap-2">
            {pages.map(([role, title], i) => (
              <li key={role} className="grid grid-cols-[7rem_1fr] items-center gap-2 text-sm">
                <code className="text-xs text-stone-500">{role}</code>
                <Input value={title} aria-label={`Title of the ${role} page`}
                  onChange={(e) => setPages(pages.map((p, j) => (j === i ? [p[0], e.target.value] : p)))} />
              </li>
            ))}
          </ol>
        )}
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <Button variant="secondary" busy={busy === "pages"} disabled={pages.length === 0}
            onClick={() => save(`/admin/taxonomy/nodes/${node.key}`, { pages }, "PATCH", "pages")}>Save page titles</Button>
          <span className="text-xs text-stone-500">Page types: {PAGE_ROLES.join(", ")}. Applies to sites whose owner confirmed this category.</span>
        </div>
        {node.website && node.website.features.length > 0 && (
          <p className="mt-3 text-sm text-stone-600">Features: {node.website.features.map((f) => `${f.label}${f.available ? "" : " (later)"}`).join(", ")}</p>
        )}
      </Card>

      <Card title="Official codes">
        {node.codes.length === 0 ? <Empty>Not mapped to an official standard yet.</Empty> : (
          <ul className="grid gap-1 text-sm">
            {node.codes.map((c) => <li key={`${c.system}${c.revision}${c.code}`}>{c.system} {c.revision} · <code>{c.code}</code> {c.title} <span className="text-stone-500">({c.relation})</span></li>)}
          </ul>
        )}
      </Card>
    </div>
  );
}

function Feedback({ onReviewed }: { onReviewed: () => void }) {
  const [rows, setRows] = useState<ClassificationFeedbackItem[] | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const load = useCallback(() => { api<ClassificationFeedbackItem[]>("/admin/taxonomy/feedback").then(setRows); }, []);
  useEffect(load, [load]);

  async function review(id: string) {
    setBusy(id);
    try { await api(`/admin/taxonomy/feedback/${id}/review`, { method: "POST" }); load(); onReviewed(); } finally { setBusy(null); }
  }

  if (rows === null) return <div className="h-40 animate-pulse rounded-lg bg-stone-100" />;
  if (rows.length === 0) return <Card><Empty>No corrections yet. They appear when a seller or staff member chooses a different category than we suggested.</Empty></Card>;
  return (
    <Card title="Where people disagreed with the suggestion">
      <p className="mb-3 text-sm text-stone-600">Add the useful ones to the labeled examples (classification_examples.json) and, if a word was missing, to the category.</p>
      <Table stack head={["When", "What they wrote", "We suggested", "They chose", "", ""]}>
        {rows.map((f) => (
          <tr key={f.id} className={cx(f.reviewed_at && "text-stone-500")}>
            <Td>{new Date(f.created_at).toLocaleDateString()}</Td>
            <Td className="max-w-xs">{f.description ?? f.comment ?? "—"}</Td>
            <Td>{f.suggested_key ?? "—"}</Td>
            <Td>{f.chosen_key ?? "—"}</Td>
            <Td>{FEEDBACK_LABEL[f.kind] ?? f.kind}</Td>
            <Td>{f.reviewed_at ? "Reviewed" : <Button size="sm" variant="secondary" busy={busy === f.id} onClick={() => review(f.id)}>Mark reviewed</Button>}</Td>
          </tr>
        ))}
      </Table>
    </Card>
  );
}

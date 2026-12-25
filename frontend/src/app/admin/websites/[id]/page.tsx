"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { useUser } from "@/components/auth-guard";
import { PageHeader } from "@/components/page-header";
import { Alert, Badge, Button, Card, Empty, Field, Input, ScoreBar, Table, Td, Textarea } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import type { ContentBlock, DeploymentRow, SeoSummary, Website } from "@/lib/types";

const label = (key: string) => key.replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase());
const when = (iso: string | null) => (iso ? new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : "—");

function size(bytes: number) {
  return bytes >= 1_048_576 ? `${(bytes / 1_048_576).toFixed(1)} MB` : `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

function SectionEditor({ websiteId, block, live, canEdit, onSaved }: {
  websiteId: string; block: ContentBlock; live: boolean; canEdit: boolean; onSaved: (blocks: ContentBlock[], section: string) => void;
}) {
  const texts = Object.entries(block.content).filter(([, v]) => typeof v === "string") as [string, string][];
  const other = Object.entries(block.content).filter(([, v]) => typeof v !== "string");
  const [values, setValues] = useState<Record<string, string>>(Object.fromEntries(texts));
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const changed = texts.filter(([key, original]) => values[key] !== original).map(([key]) => key);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const blocks = await api<ContentBlock[]>(`/websites/${websiteId}/content`, {
        method: "PUT", timeoutMs: 120_000,
        body: { section_key: block.section_key, updates: Object.fromEntries(changed.map((key) => [key, values[key]])), republish: live },
      });
      onSaved(blocks, label(block.section_key));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "The section could not be saved.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card title={label(block.section_key)} actions={<span className="text-xs text-stone-500">Last written by {block.source.replaceAll("_", " ")} · {when(block.updated_at)}</span>}>
      <form onSubmit={save} className="grid gap-4">
        {error && <Alert>{error}</Alert>}
        {texts.length === 0 && <p className="text-sm text-stone-500">This section has no plain text to edit here.</p>}
        {texts.map(([key, original]) => (
          <Field key={key} label={label(key)}>
            {original.length > 80 || original.includes("\n")
              ? <Textarea rows={Math.min(8, Math.ceil(original.length / 90) + 1)} disabled={!canEdit} value={values[key] ?? ""} onChange={(e) => setValues({ ...values, [key]: e.target.value })} />
              : <Input disabled={!canEdit} value={values[key] ?? ""} onChange={(e) => setValues({ ...values, [key]: e.target.value })} />}
          </Field>
        ))}
        {other.length > 0 && (
          <details className="text-sm">
            <summary className="cursor-pointer text-stone-600">Lists and structured parts ({other.map(([key]) => label(key).toLowerCase()).join(", ")}): view only</summary>
            <pre className="mt-2 max-h-72 overflow-auto rounded-lg bg-stone-50 p-3 text-xs">{JSON.stringify(Object.fromEntries(other), null, 2)}</pre>
          </details>
        )}
        {canEdit && texts.length > 0 && (
          <div><Button type="submit" size="sm" busy={busy} disabled={changed.length === 0}>{live ? "Save and update the live site" : "Save"}</Button></div>
        )}
      </form>
    </Card>
  );
}

export default function WebsiteDetailPage() {
  const { id } = useParams<{ id: string }>();
  const canEdit = useUser().role !== "readonly";
  const [site, setSite] = useState<Website | null>(null);
  const [blocks, setBlocks] = useState<ContentBlock[] | null>(null);
  const [seo, setSeo] = useState<SeoSummary | null>(null);
  const [deployments, setDeployments] = useState<DeploymentRow[]>([]);
  const [failed, setFailed] = useState(false);
  const [notice, setNotice] = useState<{ tone: "green" | "amber"; text: string } | null>(null);

  const load = useCallback(() => {
    return Promise.all([
      api<Website>(`/websites/${id}`), api<ContentBlock[]>(`/websites/${id}/content`),
      api<SeoSummary | null>(`/websites/${id}/seo`), api<DeploymentRow[]>(`/websites/${id}/deployments`),
    ]).then(([w, c, s, d]) => { setSite(w); setBlocks(c); setSeo(s); setDeployments(d); return d; }).catch(() => { setFailed(true); return null; });
  }, [id]);
  useEffect(() => { load(); }, [load]);

  async function saved(next: ContentBlock[], section: string, live: boolean) {
    setBlocks(next);
    const history = await load();   // newest first: the last try to publish says whether visitors see the change
    if (!live) setNotice({ tone: "green", text: `${section} saved.` });
    else if (history?.[0]?.status === "failed") setNotice({ tone: "amber", text: `${section} saved, but the live site couldn't be updated. We're trying again automatically; see the publishing history below.` });
    else setNotice({ tone: "green", text: `${section} saved and the live site updated.` });
  }

  if (failed) return <Empty>This website could not be loaded. <Link className="text-ube-700 underline" href="/admin/websites">Back to websites</Link></Empty>;
  if (!site || !blocks) return <Empty>Loading…</Empty>;
  const live = site.status === "published";
  const issues = site.quality_report?.issues ?? [];
  return (
    <>
      <PageHeader title={site.subdomain} description={live ? "Live. Saving a section updates the public site."
        : site.status === "unpublished" ? "Taken down. It stays offline until staff publish it again."
        : "Not live. Changes stay private until the site is published or claimed."}
        actions={<Link href="/admin/websites" className="text-sm text-ube-700 underline">All websites</Link>} />
      {notice && <div className="mb-4"><Alert tone={notice.tone}>{notice.text}</Alert></div>}
      <div className="mb-6 grid gap-6 lg:grid-cols-2">
        <Card title="State">
          <div className="flex flex-wrap items-center gap-2">
            <Badge>{site.status}</Badge>
            {site.is_claimed && <Badge tone="green">claimed</Badge>}
            <span className="text-sm text-stone-600">Version {site.version}</span>
            {live && site.url && <a href={site.url} target="_blank" rel="noopener" className="text-sm text-ube-700 underline">Open the live site</a>}
          </div>
          <div className="mt-4 flex items-center gap-3 text-sm"><span className="text-stone-600">Quality</span><ScoreBar value={site.quality_score} /></div>
          {issues.length > 0 && <ul className="mt-3 list-disc space-y-0.5 pl-5 text-sm text-stone-600">{issues.map((issue) => <li key={issue}>{issue}</li>)}</ul>}
        </Card>
        <Card title="Search listing">
          {seo ? (
            <div className="space-y-2 text-sm">
              <div className="font-medium text-ube-900">{seo.page_title}</div>
              <p className="text-stone-600">{seo.meta_description}</p>
              <div className="flex items-center gap-3"><span className="text-stone-600">SEO score</span><ScoreBar value={seo.seo_score} /></div>
              <p className="text-xs text-stone-500">{[...seo.keywords, ...seo.local_keywords].slice(0, 12).join(" · ")}</p>
            </div>
          ) : <p className="text-sm text-stone-500">No search details were generated for this site.</p>}
        </Card>
      </div>
      <h2 className="mb-3 text-sm font-semibold">Content</h2>
      <div className="mb-6 space-y-4">
        {blocks.length === 0 ? <Empty>This site has no content yet.</Empty> : blocks.map((block) => (
          <SectionEditor key={`${block.section_key}:${block.updated_at}`} websiteId={site.id} block={block} live={live} canEdit={canEdit}
            onSaved={(next, section) => saved(next, section, live)} />
        ))}
      </div>
      <Card title="Publishing history">
        {deployments.length === 0 ? <Empty>This site has never been published.</Empty> : (
          <Table stack head={["Version", "Result", "Files", "Size", "Started", "Problem"]}>
            {deployments.map((d) => (
              <tr key={d.id}>
                <Td className="tabular-nums">v{d.version}</Td>
                <Td><Badge>{d.status}</Badge></Td>
                <Td className="tabular-nums">{d.file_count}</Td>
                <Td className="tabular-nums">{size(d.size_bytes)}</Td>
                <Td className="whitespace-nowrap text-xs text-stone-500">{when(d.started_at)}</Td>
                <Td className="max-w-sm break-words text-xs text-red-700">{d.error ?? ""}</Td>
              </tr>
            ))}
          </Table>
        )}
      </Card>
    </>
  );
}

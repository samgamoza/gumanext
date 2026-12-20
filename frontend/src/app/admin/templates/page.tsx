"use client";

import { useCallback, useEffect, useState } from "react";
import { PageHeader } from "@/components/page-header";
import { useUser } from "@/components/auth-guard";
import { Alert, Badge, Button, Card, Field, Input, Select, Textarea } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import type { Template } from "@/lib/types";

type Edit = { id: string; name: string; description: string; status: string; is_default: boolean; industries: string };

export default function TemplatesPage() {
  const admin = useUser().role === "admin";
  const [edit, setEdit] = useState<Edit | null>(null);
  const [saving, setSaving] = useState(false);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    if (!edit) return;
    setSaving(true);
    try {
      await api(`/templates/${edit.id}`, { method: "PATCH", body: {
        name: edit.name.trim(), description: edit.description.trim() || null, status: edit.status, is_default: edit.is_default,
        industries: edit.industries.split(",").map((s) => s.trim()).filter(Boolean),
      } });
      setNotice({ tone: "green", text: `${edit.name} saved.` });
      setEdit(null);
      load();
    } catch (err) {
      setNotice({ tone: "red", text: err instanceof ApiError ? err.message : "The template could not be saved." });
    } finally {
      setSaving(false);
    }
  }

  const [templates, setTemplates] = useState<Template[]>([]);
  const [notice, setNotice] = useState<{ tone: "red" | "green"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    api<Template[]>("/templates").then(setTemplates);
  }, []);
  useEffect(load, [load]);

  async function sync() {
    setBusy(true);
    try {
      const r = await api<{ templates_created: number; templates_updated: number; components_registered: number }>(
        "/templates/sync", { body: {} });
      setNotice({ tone: "green", text: `Synced: ${r.templates_created} new, ${r.templates_updated} updated, ${r.components_registered} components.` });
      load();
    } catch (err) {
      setNotice({ tone: "red", text: err instanceof ApiError ? err.message : "Sync failed" });
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader
        title="Templates"
        description="Master templates from /templates/manifests. Industry decides the template; AI only fills content."
        actions={<Button variant="secondary" busy={busy} onClick={sync}>Sync from repository</Button>}
      />
      {notice && <div className="mb-4"><Alert tone={notice.tone}>{notice.text}</Alert></div>}
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {templates.map((t) => (
          <Card key={t.id}>
            {edit?.id === t.id ? (
              <form onSubmit={save} className="grid gap-4">
                <Field label="Name"><Input required value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} /></Field>
                <Field label="Description"><Textarea rows={3} value={edit.description} onChange={(e) => setEdit({ ...edit, description: e.target.value })} /></Field>
                <Field label="Status" hint="Only active templates are used for new sites.">
                  <Select value={edit.status} onChange={(e) => setEdit({ ...edit, status: e.target.value })}>
                    <option value="draft">Draft</option><option value="active">Active</option><option value="deprecated">Deprecated</option>
                  </Select>
                </Field>
                <Field label="Industries" hint="Comma-separated. Businesses in these industries get this template.">
                  <Input value={edit.industries} onChange={(e) => setEdit({ ...edit, industries: e.target.value })} />
                </Field>
                <label className="flex items-center gap-2 text-sm">
                  <input type="checkbox" checked={edit.is_default} onChange={(e) => setEdit({ ...edit, is_default: e.target.checked })} />
                  Default for its category
                </label>
                <div className="flex gap-2">
                  <Button type="submit" size="sm" busy={saving}>Save</Button>
                  <Button type="button" size="sm" variant="ghost" onClick={() => setEdit(null)}>Cancel</Button>
                </div>
              </form>
            ) : (<>
            <div className="flex items-start justify-between gap-3">
              <div>
                <div className="font-semibold">{t.name}</div>
                <div className="font-mono text-xs text-stone-500">{t.slug}</div>
              </div>
              <div className="flex gap-1.5">
                {t.is_default && <Badge tone="blue">default</Badge>}
                <Badge>{t.status}</Badge>
              </div>
            </div>
            <div className="mt-4 flex overflow-hidden rounded-md ring-1 ring-line">
              {Object.entries(t.theme.palette ?? {}).slice(0, 6).map(([name, color]) => (
                <div key={name} title={`${name} ${color}`} className="h-6 flex-1" style={{ background: color }} />
              ))}
            </div>
            <p className="mt-3 text-sm text-stone-600">{t.description}</p>
            <div className="mt-3 text-xs text-stone-500">
              <span className="font-medium text-stone-700">Pages:</span> {t.pages.map((p) => p.title ?? p.slug).join(" · ")}
            </div>
            <div className="mt-1 text-xs text-stone-500">
              <span className="font-medium text-stone-700">Industries:</span> {t.industries.join(", ") || t.category}
            </div>
            {admin && (
              <div className="mt-4">
                <Button size="sm" variant="secondary" onClick={() => setEdit({ id: t.id, name: t.name, description: t.description ?? "",
                  status: t.status, is_default: t.is_default, industries: t.industries.join(", ") })}>Edit</Button>
              </div>
            )}
            </>)}
          </Card>
        ))}
      </div>
    </>
  );
}

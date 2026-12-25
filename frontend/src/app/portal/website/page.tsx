"use client";

import { useCallback, useEffect, useState } from "react";
import { Alert, Badge, Button, Card, Field, Input, Select, Textarea } from "@/components/ui";
import { ApiError, api, problemMessage } from "@/lib/api";
import { MediaLibrary, SeoPanel, Thumb } from "@/components/media";
import { PageHeader } from "@/components/page-header";
import { OwnerOnly } from "@/components/portal-access";
import { SiteWaiting, savedOnSiteText } from "@/components/site-waiting";
import type { ContentBlock, CustomerDashboard, Media } from "@/lib/types";

const SECTION_LABELS: Record<string, string> = {
  hero: "Homepage banner", about: "About", services: "Services", faq: "FAQ", cta: "Call to action",
  contact: "Contact", testimonials: "Testimonials", gallery: "Gallery",
};
const TEXT_FIELDS: Record<string, string[]> = {
  hero: ["headline", "subheadline", "cta_label"],
  about: ["heading", "company_story", "mission_statement", "service_summary"],
  services: ["heading", "intro"],
  faq: ["heading"],
  cta: ["heading", "text", "button_label"],
  contact: ["heading", "intro"],
  testimonials: ["heading"],
  gallery: ["heading"],
};
const ITEM_FIELDS: Record<string, [string, string]> = {
  services: ["name", "description"], faq: ["question", "answer"], testimonials: ["author", "quote"],
};
const LONG = new Set(["company_story", "subheadline", "description", "answer", "quote", "text"]);
/** Field names an owner wouldn't recognise, in their words. Everything else is the name with spaces. */
const FIELD_LABELS: Record<string, string> = {
  cta_label: "Button text", button_label: "Button text", text: "Text", company_story: "Your story",
  mission_statement: "What you stand for", service_summary: "What you offer, in one line",
  subheadline: "Line under the headline",
};
const label = (s: string) => FIELD_LABELS[s] ?? s.replaceAll("_", " ").replace(/^\w/, (c) => c.toUpperCase());

type ImageRef = { asset_id: string; alt: string };

function ContentEditor({ onSaved, media }: { onSaved: () => Promise<CustomerDashboard | null>; media: Media[] }) {
  const [blocks, setBlocks] = useState<ContentBlock[]>([]);
  const [section, setSection] = useState("hero");
  const [draft, setDraft] = useState<Record<string, unknown>>({});
  const [status, setStatus] = useState<{ tone: "red" | "green"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [imageTouched, setImageTouched] = useState(false);

  useEffect(() => {
    api<ContentBlock[]>("/customer/content").then(setBlocks);
  }, []);
  useEffect(() => {
    setDraft(blocks.find((b) => b.section_key === section)?.content ?? {});
    setStatus(null);
    setImageTouched(false);
  }, [section, blocks]);

  const editable = blocks.filter((b) => b.section_key in TEXT_FIELDS);
  const itemKeys = ITEM_FIELDS[section];
  const items = (draft.items as Record<string, string>[] | undefined) ?? [];

  async function save() {
    setBusy(true);
    const fields = [...(TEXT_FIELDS[section] ?? []), ...(itemKeys ? ["items"] : []),
      ...(section === "gallery" ? ["images"] : []), ...(section === "hero" && imageTouched ? ["image"] : [])];
    const updates = Object.fromEntries(fields.filter((f) => f in draft).map((f) => [f, draft[f]]));
    try {
      setBlocks(await api<ContentBlock[]>("/customer/content", { method: "PUT", body: { section_key: section, updates } }));
      const now = await onSaved();
      setStatus({ tone: "green", text: savedOnSiteText(now?.website, "Saved and published.") });
    } catch (err) {
      setStatus({ tone: "red", text: err instanceof ApiError ? err.message : "Save failed" });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card title="Website content" actions={
      <Select value={section} onChange={(e) => setSection(e.target.value)} className="h-8 w-48">
        {editable.map((b) => <option key={b.section_key} value={b.section_key}>{SECTION_LABELS[b.section_key] ?? b.section_key}</option>)}
      </Select>
    }>
      <div className="grid gap-4">
        {(TEXT_FIELDS[section] ?? []).map((f) => (
          <Field key={f} label={label(f)}>
            {LONG.has(f) ? (
              <Textarea rows={3} value={String(draft[f] ?? "")} onChange={(e) => setDraft({ ...draft, [f]: e.target.value })} />
            ) : (
              <Input value={String(draft[f] ?? "")} onChange={(e) => setDraft({ ...draft, [f]: e.target.value })} />
            )}
          </Field>
        ))}
        {itemKeys && (
          <div className="grid gap-3">
            <div className="text-sm font-medium">Items</div>
            {items.map((item, i) => (
              <div key={i} className="grid gap-2 rounded-lg border border-line p-3">
                <Input placeholder={label(itemKeys[0])} value={item[itemKeys[0]] ?? ""}
                  onChange={(e) => setDraft({ ...draft, items: items.map((it, j) => j === i ? { ...it, [itemKeys[0]]: e.target.value } : it) })} />
                <Textarea rows={2} placeholder={label(itemKeys[1])} value={item[itemKeys[1]] ?? ""}
                  onChange={(e) => setDraft({ ...draft, items: items.map((it, j) => j === i ? { ...it, [itemKeys[1]]: e.target.value } : it) })} />
                <div><Button size="sm" variant="ghost" onClick={() => setDraft({ ...draft, items: items.filter((_, j) => j !== i) })}>Remove</Button></div>
              </div>
            ))}
            <div>
              <Button size="sm" variant="secondary" onClick={() => setDraft({ ...draft, items: [...items, { [itemKeys[0]]: "", [itemKeys[1]]: "" }] })}>
                Add item
              </Button>
            </div>
          </div>
        )}
        {section === "gallery" && (
          <div className="grid gap-2">
            <div className="text-sm font-medium">Photos shown in your gallery</div>
            {media.length === 0 ? <p className="text-sm text-stone-500">Upload photos below first.</p> : (
              <div className="grid grid-cols-3 gap-2 sm:grid-cols-6">
                {media.map((m) => {
                  const images = (draft.images as ImageRef[] | undefined) ?? [];
                  const selected = images.some((i) => i.asset_id === m.id);
                  return (
                    <button key={m.id} type="button" aria-pressed={selected}
                      onClick={() => setDraft({ ...draft, images: selected ? images.filter((i) => i.asset_id !== m.id)
                        : [...images, { asset_id: m.id, alt: m.alt_text ?? "" }] })}
                      className={`rounded-lg p-0.5 ring-2 ${selected ? "ring-ube-700" : "ring-transparent"}`}>
                      <Thumb id={m.id} alt={m.alt_text ?? ""} />
                    </button>
                  );
                })}
              </div>
            )}
          </div>
        )}
        {section === "hero" && media.length > 0 && (
          <Field label="Banner image" hint="Use one of your photos instead of the generated artwork.">
            <Select value={(draft.image as ImageRef & { source?: string } | null)?.source === "upload"
              ? (draft.image as ImageRef).asset_id : ""}
              onChange={(e) => {
                const m = media.find((x) => x.id === e.target.value);
                setImageTouched(true);
                setDraft({ ...draft, image: m ? { asset_id: m.id, alt: m.alt_text ?? "" } : null });
              }}>
              <option value="">Generated artwork</option>
              {media.map((m) => <option key={m.id} value={m.id}>{m.alt_text || `Photo ${m.id.slice(0, 6)}`}</option>)}
            </Select>
          </Field>
        )}
        {status && <Alert tone={status.tone}>{status.text}</Alert>}
        <div><Button onClick={save} busy={busy}>Save and publish</Button></div>
      </div>
    </Card>
  );
}

function ProfileForm({ dashboard, onSaved }: { dashboard: CustomerDashboard; onSaved: (d: CustomerDashboard) => void }) {
  const b = dashboard.business;
  const [form, setForm] = useState({
    name: b.name ?? "", description: b.description ?? "", phone: b.phone ?? "", email: b.email ?? "",
    address: b.address ?? "", facebook: b.facebook ?? "",
  });
  const [status, setStatus] = useState<{ tone: "red" | "green"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      const body = Object.fromEntries(Object.entries(form).map(([k, v]) => [k, v.trim() || null]));
      const now = await api<CustomerDashboard>("/customer/profile", { method: "PUT", body: { ...body, name: form.name } });
      onSaved(now);
      setStatus({ tone: "green", text: savedOnSiteText(now.website, "Business details updated.") });
    } catch (err) {
      setStatus({ tone: "red", text: err instanceof ApiError ? err.message : "Save failed" });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card title="Business details">
      <form onSubmit={save} className="grid gap-4 sm:grid-cols-2">
        <Field label="Business name"><Input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></Field>
        <Field label="Phone"><Input value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} /></Field>
        <Field label="Email"><Input type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></Field>
        <Field label="Facebook page"><Input value={form.facebook} onChange={(e) => setForm({ ...form, facebook: e.target.value })} /></Field>
        <div className="sm:col-span-2"><Field label="Address"><Input value={form.address} onChange={(e) => setForm({ ...form, address: e.target.value })} /></Field></div>
        <div className="sm:col-span-2"><Field label="Description"><Textarea rows={3} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></Field></div>
        {status && <div className="sm:col-span-2"><Alert tone={status.tone}>{status.text}</Alert></div>}
        <div><Button type="submit" busy={busy}>Save details</Button></div>
      </form>
    </Card>
  );
}

function Website() {
  const [dashboard, setDashboard] = useState<CustomerDashboard | null>(null);
  const [media, setMedia] = useState<Media[]>([]);
  const [error, setError] = useState("");

  const load = useCallback(() => {
    api<Media[]>("/customer/media").then(setMedia).catch(() => setMedia([]));
    return api<CustomerDashboard>("/customer/dashboard").then((d) => { setDashboard(d); return d; })
      .catch((err) => { setError(problemMessage(err)); return null; });
  }, []);
  useEffect(() => { load(); }, [load]);
  // "/portal/website#photos": the part it names is only on the page once this has loaded.
  const loaded = dashboard !== null;
  useEffect(() => {
    if (loaded && window.location.hash) document.getElementById(window.location.hash.slice(1))?.scrollIntoView();
  }, [loaded]);

  const site = dashboard?.website;
  return (
    <>
      <PageHeader title="My Website" description="Change the words, photos and details customers see. Changes are published when you save."
        actions={site && <Badge>{site.status}</Badge>} />
      {error && <div className="mb-4"><Alert tone="amber">{error}</Alert></div>}
      {dashboard && (
        <div className="grid grid-cols-1 gap-6">
          <SiteWaiting site={site} canSave />
          {site?.url && (
            <a href={site.url} target="_blank" rel="noopener" className="inline-flex min-h-11 items-center break-all text-sm text-ube-700 underline">{site.url}</a>
          )}
          {dashboard.seo && <SeoPanel seo={dashboard.seo} />}
          <ContentEditor onSaved={load} media={media} />
          <div id="photos" className="scroll-mt-6"><MediaLibrary media={media} onChange={load} /></div>
          <div id="profile" className="scroll-mt-6"><ProfileForm dashboard={dashboard} onSaved={setDashboard} /></div>
        </div>
      )}
    </>
  );
}

export default function WebsitePage() {
  return <OwnerOnly><Website /></OwnerOnly>;
}

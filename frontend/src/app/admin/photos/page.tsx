"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { PageHeader } from "@/components/page-header";
import { Alert, Button, Card, Empty, Select, cx } from "@/components/ui";
import { ApiError, api, apiBlobUrl } from "@/lib/api";
import type { LibraryPhoto, PhotoLibraryOverview, PhotoReviewStatus } from "@/lib/types";

const TABS: { value: PhotoReviewStatus; label: string }[] = [
  { value: "pending", label: "Waiting for review" },
  { value: "approved", label: "Approved" },
  { value: "rejected", label: "Rejected" },
];

/** One photograph, loaded with the staff sign-in (the library is not public). */
function Photo({ id, alt }: { id: string; alt: string }) {
  const [url, setUrl] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let made: string | null = null;
    let gone = false;
    apiBlobUrl(`/admin/photo-library/photos/${id}/file`)
      .then((u) => { made = u; if (gone) URL.revokeObjectURL(u); else setUrl(u); })
      .catch(() => setFailed(true));
    return () => { gone = true; if (made) URL.revokeObjectURL(made); };
  }, [id]);
  if (failed) return <div className="grid aspect-video place-items-center bg-stone-100 text-sm text-stone-500">Image unavailable</div>;
  if (!url) return <div className="aspect-video animate-pulse bg-stone-100" aria-hidden="true" />;
  // eslint-disable-next-line @next/next/no-img-element -- an object URL made in the browser; next/image cannot load it
  return <img src={url} alt={alt} className="block aspect-video w-full object-cover" />;
}

export default function PhotoLibraryPage() {
  const [overview, setOverview] = useState<PhotoLibraryOverview | null>(null);
  const [tab, setTab] = useState<PhotoReviewStatus>("pending");
  const [industry, setIndustry] = useState("");
  const [photos, setPhotos] = useState<LibraryPhoto[] | null>(null);
  const [notice, setNotice] = useState<{ tone: "red" | "green"; text: string } | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const load = useCallback(() => {
    api<PhotoLibraryOverview>("/admin/photo-library").then(setOverview);
    api<LibraryPhoto[]>(`/admin/photo-library/photos?review_status=${tab}${industry ? `&industry=${industry}` : ""}`).then(setPhotos);
  }, [tab, industry]);
  useEffect(load, [load]);

  const labels = useMemo(() => Object.fromEntries((overview?.industries ?? []).map((i) => [i.industry, i.label])), [overview]);

  async function review(photo: LibraryPhoto, decision: "approve" | "reject") {
    setBusy(`${photo.id}:${decision}`);
    try {
      await api(`/admin/photo-library/photos/${photo.id}/review`, { body: { decision } });
      setNotice(null);
      load();
    } catch (err) {
      setNotice({ tone: "red", text: err instanceof ApiError ? err.message : "Request failed" });
    } finally {
      setBusy(null);
    }
  }

  return (
    <>
      <PageHeader title="Photo library"
        description="Photographs for website headers. A site only ever gets one you approved here, for its own industry. Everything else gets the abstract artwork." />

      {overview && !overview.photos_in_use && (
        <div className="mb-4"><Alert tone="amber">
          Photographs are switched off (image backend: {overview.backend}), so every site gets artwork. Approved photographs are used once a photo backend is on.
        </Alert></div>
      )}

      <Card title="Coverage">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-line text-left text-xs text-stone-500">
                <th className="px-5 py-2.5 font-medium">Industry</th>
                <th className="px-3 py-2.5 font-medium">Approved</th>
                <th className="px-3 py-2.5 font-medium">Waiting</th>
                <th className="px-3 py-2.5 font-medium">Rejected</th>
                <th className="px-5 py-2.5 font-medium">On sites</th>
              </tr>
            </thead>
            <tbody>
              {overview?.industries.map((i) => (
                <tr key={i.industry} className="border-b border-line last:border-0">
                  <td className="px-5 py-2.5 font-medium">{i.label}</td>
                  <td className="px-3 py-2.5 tabular-nums">{i.approved} of {i.wanted}</td>
                  <td className="px-3 py-2.5 tabular-nums">{i.pending || "—"}</td>
                  <td className="px-3 py-2.5 tabular-nums">{i.rejected || "—"}</td>
                  <td className={cx("px-5 py-2.5", i.approved ? "text-ink" : "text-stone-500")}>{i.approved ? "Photographs" : "Artwork"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {overview && overview.without_scenes.length > 0 && (
          <p className="border-t border-line px-5 py-3 text-xs text-stone-500">
            No photographs are made for: {overview.without_scenes.join(", ")}. These always get artwork.
          </p>
        )}
      </Card>

      <div className="mb-4 mt-6 flex flex-wrap items-end justify-between gap-3 border-b border-line">
        <div className="flex gap-1 overflow-x-auto overflow-y-hidden">
          {TABS.map((t) => (
            <button key={t.value} role="tab" aria-selected={tab === t.value} onClick={() => setTab(t.value)} className={cx(
              "-mb-px whitespace-nowrap border-b-2 px-3 py-2 text-sm font-medium",
              tab === t.value ? "border-ube-700 text-ink" : "border-transparent text-stone-500 hover:text-ink",
            )}>{t.label}</button>
          ))}
        </div>
        <div className="pb-2">
          <Select aria-label="Industry" value={industry} onChange={(e) => setIndustry(e.target.value)} className="w-52">
            <option value="">All industries</option>
            {overview?.industries.map((i) => <option key={i.industry} value={i.industry}>{i.label}</option>)}
          </Select>
        </div>
      </div>

      {notice && <div className="mb-4"><Alert tone={notice.tone}>{notice.text}</Alert></div>}

      {photos && photos.length === 0 ? (
        <Empty>{tab === "pending" ? "Nothing is waiting for review." : "Nothing here."}</Empty>
      ) : (
        <ul className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {photos?.map((p) => {
            const label = labels[p.industry ?? ""] ?? p.industry ?? "";
            return (
              <li key={p.id} className="overflow-hidden rounded-xl border border-line bg-white">
                <Photo id={p.id} alt={`${label}: ${p.scene ?? ""}`} />
                <div className="grid gap-2 p-4">
                  <p className="text-sm font-semibold">{label}</p>
                  <p className="text-sm leading-relaxed text-stone-600"><span className="font-medium text-ink">Should show:</span> {p.scene}</p>
                  {p.used_for !== "everywhere" && <p className="text-sm text-stone-600">{p.used_for === "home" ? "Only for businesses in the Philippines" : "Only for businesses outside the Philippines"}</p>}
                  {p.usage_count > 0 && <p className="text-xs text-stone-500">On {p.usage_count} {p.usage_count === 1 ? "site" : "sites"}</p>}
                  <div className="mt-1 flex gap-2">
                    {p.review_status !== "approved" && (
                      <Button size="sm" busy={busy === `${p.id}:approve`} disabled={!!busy} onClick={() => review(p, "approve")}>Approve</Button>
                    )}
                    {p.review_status !== "rejected" && (
                      <Button size="sm" variant="danger" busy={busy === `${p.id}:reject`} disabled={!!busy} onClick={() => review(p, "reject")}>Reject</Button>
                    )}
                  </div>
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </>
  );
}

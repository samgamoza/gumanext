"use client";

import { useState } from "react";
import { Alert, Button, Empty } from "@/components/ui";
import { api, problemMessage } from "@/lib/api";
import type { Lead } from "@/lib/types";

/** The owner has dealt with a message, by phone or however they like: we can't see that, so they say so. */
export function MessageDone({ id, onDone }: { id: string; onDone: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function done() {
    setBusy(true);
    setError("");
    try {
      await api(`/customer/leads/${id}/done`, { method: "POST" });
      onDone();
    } catch (e) {
      setError(problemMessage(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <Button size="sm" variant="secondary" busy={busy} onClick={done}>Mark as done</Button>
      {error && <Alert>{error}</Alert>}
    </>
  );
}

const reach = "inline-flex min-h-11 items-center break-all font-medium text-ube-800 underline underline-offset-4";

/** Contact-form messages, newest first. With `onDone`, the ones still waiting can be marked as done. */
export function Messages({ items, onDone }: { items: Lead[]; onDone?: () => void }) {
  if (items.length === 0) return <Empty>Messages from your website&apos;s contact form will appear here.</Empty>;
  return (
    <ul className="divide-y divide-line">
      {items.map((m) => (
        <li key={m.id} className="py-4 first:pt-0 last:pb-0">
          <div className="flex justify-between gap-4">
            <span className="min-w-0 font-medium">{m.name}</span>
            <time dateTime={m.created_at} className="shrink-0 text-stone-600">{new Date(m.created_at).toLocaleString([], { day: "numeric", month: "short", year: "numeric", hour: "numeric", minute: "2-digit" })}</time>
          </div>
          <div className="flex flex-wrap gap-x-5">
            {m.phone && <a href={`tel:${m.phone.replace(/[^\d+]/g, "")}`} className={reach}>{m.phone}</a>}
            {m.email && <a href={`mailto:${m.email}`} className={reach}>{m.email}</a>}
          </div>
          <p className="mt-1 whitespace-pre-wrap">{m.message}</p>
          {onDone && (
            <div className="mt-3 flex flex-wrap items-center gap-2">
              {m.waiting ? <MessageDone id={m.id} onDone={onDone} /> : <span className="text-sm text-stone-600">Done</span>}
            </div>
          )}
        </li>
      ))}
    </ul>
  );
}

"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { EmailComposer } from "@/components/email-composer";
import { MessageDone } from "@/components/messages";
import { Alert, Button, Card } from "@/components/ui";
import { api, problemMessage } from "@/lib/api";
import type { FollowUp } from "@/lib/types";

const KINDS: Record<FollowUp["kind"], { label: string; href?: string; action?: string }> = {
  message: { label: "Sent you a message" },
  approve_booking: { label: "Wants to book", href: "/portal/bookings", action: "Approve or decline" },
  close_booking: { label: "Did they come?", href: "/portal/bookings", action: "Mark it" },
  answer_question: { label: "Asked your website", href: "/portal/assistant#questions", action: "Answer" },
  reply: { label: "Waiting for a reply" },
  check_in: { label: "It's been quiet for a few days" },
};
const SHOWN = 6;
const link = "gw-press inline-flex h-11 items-center rounded-md bg-glow px-5 text-[0.9375rem] font-semibold text-white hover:bg-ube-500";

function ago(iso: string | null) {
  if (!iso) return "";
  const days = Math.floor((Date.now() - new Date(iso).getTime()) / 864e5);
  return days < 1 ? "today" : days === 1 ? "yesterday" : `${days} days ago`;
}

function Item({ f, onSent, onDone }: { f: FollowUp; onSent: () => void; onDone: () => void }) {
  const [writing, setWriting] = useState(false);
  const kind = KINDS[f.kind];
  return (
    <li className="grid gap-3 py-4 first:pt-0 last:pb-0">
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <div className="min-w-0">
          <p className="text-sm text-stone-700">{kind.label}{f.since && ` · ${ago(f.since)}`}{(f.times ?? 1) > 1 && ` · asked ${f.times} times`}</p>
          <p className="text-lg font-semibold">{f.title}</p>
          {f.detail && <p className="whitespace-pre-wrap text-stone-700">{f.detail}</p>}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {kind.href && <Link href={kind.href} className={link}>{kind.action}</Link>}
          {f.contact?.phone && <a href={`tel:+${f.contact.phone}`} className={link}>Call</a>}
          {f.contact?.email && f.draft && !f.contact.messages_stopped && (
            <Button size="sm" variant="secondary" aria-expanded={writing} onClick={() => setWriting(!writing)}>{writing ? "Close email" : "Write an email"}</Button>
          )}
          {/* On plans where emails aren't sent from here, their own email app opens. */}
          {f.kind === "message" && f.contact?.email && !f.draft && <a href={`mailto:${f.contact.email}`} className={link}>Email</a>}
          {f.kind === "message" && <MessageDone id={f.subject_id} onDone={onDone} />}
        </div>
      </div>
      {writing && f.contact && f.draft && <EmailComposer contactId={f.contact.id} draft={f.draft} onSent={onSent} />}
    </li>
  );
}

/** People and questions waiting for the business, worked out from its own records. */
export function FollowUps() {
  const [items, setItems] = useState<FollowUp[] | null>(null);
  const [error, setError] = useState("");
  const [sent, setSent] = useState(false);
  const [all, setAll] = useState(false);
  const load = useCallback(() => {
    api<FollowUp[]>("/customer/follow-ups").then(setItems).catch((e) => setError(problemMessage(e)));
  }, []);
  useEffect(load, [load]);

  if (error) return <Alert tone="amber">{error}</Alert>;
  if (!items) return null;
  return (
    <Card waiting={items.length > 0} title={items.length ? `Waiting for you (${items.length})` : "Waiting for you"}>
      {sent && <div className="mb-4"><Alert tone="green">Email sent.</Alert></div>}
      {items.length === 0 ? (
        <p className="text-sm text-stone-600">Nothing right now. New messages, bookings to approve and questions from your website show up here.</p>
      ) : (
        <ul className="divide-y divide-lamp-200">
          {(all ? items : items.slice(0, SHOWN)).map((f) => <Item key={`${f.kind}:${f.subject_id}`} f={f} onSent={() => { setSent(true); load(); }} onDone={() => { setSent(false); load(); }} />)}
        </ul>
      )}
      {!all && items.length > SHOWN && <div className="mt-3"><Button size="sm" variant="ghost" onClick={() => setAll(true)}>Show all {items.length}</Button></div>}
    </Card>
  );
}

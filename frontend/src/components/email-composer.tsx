"use client";

import { useState } from "react";
import { Alert, Button, Field, Input, Textarea } from "@/components/ui";
import { api, problemMessage } from "@/lib/api";
import type { EmailDraft } from "@/lib/types";

/** One email to one customer. The draft is a starting point: nothing goes out until someone presses Send. */
export function EmailComposer({ contactId, draft, onSent }: { contactId: string; draft: EmailDraft; onSent: () => void }) {
  const [mail, setMail] = useState(draft);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function send(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api(`/customer/crm/contacts/${contactId}/email`, { body: mail });
      onSent();
    } catch (err) {
      setError(problemMessage(err));
      setBusy(false);
    }
  }

  return (
    <form onSubmit={send} className="grid gap-3 rounded-lg border border-line bg-stone-50 p-3">
      <Field label="Subject"><Input required minLength={2} maxLength={200} value={mail.subject} onChange={(e) => setMail({ ...mail, subject: e.target.value })} /></Field>
      <Field label="Message" hint="We add a link that lets them stop these emails. Their reply goes to your business email.">
        <Textarea required minLength={2} maxLength={4000} rows={6} value={mail.body} onChange={(e) => setMail({ ...mail, body: e.target.value })} />
      </Field>
      {error && <Alert>{error}</Alert>}
      <div><Button type="submit" size="sm" busy={busy}>Send email</Button></div>
    </form>
  );
}

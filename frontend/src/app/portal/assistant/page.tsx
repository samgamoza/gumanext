"use client";

import { useCallback, useEffect, useState } from "react";
import { FeatureGate } from "@/components/feature-gate";
import { PageHeader } from "@/components/page-header";
import { SiteWaiting, savedText } from "@/components/site-waiting";
import { Alert, Badge, Button, Card, Empty, Field, Input, Textarea } from "@/components/ui";
import { AssistantUsage } from "@/components/assistant-usage";
import { usePortalAccess } from "@/components/portal-access";
import { ApiError, api, problemMessage } from "@/lib/api";
import type { ChatbotSettings, Conversation, ConversationDetail, KnowledgeEntry, UnansweredQuestion } from "@/lib/types";

/** What visitors asked and the assistant didn't know. Answering here teaches it. */
function QuestionsCard({ onAnswered }: { onAnswered: () => void }) {
  const [questions, setQuestions] = useState<UnansweredQuestion[] | null>(null);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState<string | null>(null);
  const [notice, setNotice] = useState<{ tone: "red" | "green"; text: string } | null>(null);
  const load = useCallback(() => {
    api<UnansweredQuestion[]>("/customer/chatbot/questions").then(setQuestions).catch((e) => setNotice({ tone: "red", text: problemMessage(e) }));
  }, []);
  useEffect(load, [load]);

  async function settle(id: string, action: "answer" | "dismiss") {
    setBusy(id);
    setNotice(null);
    try {
      await api(`/customer/chatbot/questions/${id}/${action}`, { body: action === "answer" ? { answer: answers[id] } : {} });
      setNotice(action === "answer" ? { tone: "green", text: "Saved. The assistant will use your answer from now on." } : null);
      if (action === "answer") onAnswered();
    } catch (e) {
      setNotice({ tone: "red", text: problemMessage(e) });
    } finally {
      setBusy(null);
      load();
    }
  }

  return (
    <div id="questions" className="scroll-mt-6">
      <Card title="Questions waiting for you">
        {notice && <div className="mb-4"><Alert tone={notice.tone}>{notice.text}</Alert></div>}
        {questions?.length === 0 && <Empty>No questions waiting. When a visitor asks something the assistant doesn&apos;t know, it appears here.</Empty>}
        {questions && questions.length > 0 && (
          <ul className="grid gap-5">
            {questions.map((q) => (
              <li key={q.id} className="grid gap-2 text-sm">
                <div>
                  <p className="font-medium">{q.question}</p>
                  <p className="text-xs text-stone-600">
                    {q.kind === "booking" && "Wants to book a time. "}
                    {q.times_asked > 1 && `Asked ${q.times_asked} times. `}Last asked {new Date(q.last_asked_at).toLocaleDateString()}
                  </p>
                </div>
                {q.kind === "question" && (
                  <Textarea rows={2} aria-label={`Your answer to: ${q.question}`} placeholder="Your answer, as you'd say it to a customer"
                    value={answers[q.id] ?? ""} onChange={(e) => setAnswers({ ...answers, [q.id]: e.target.value })} />
                )}
                <div className="flex flex-wrap gap-2">
                  {q.kind === "question" && (
                    <Button size="sm" busy={busy === q.id} disabled={(answers[q.id] ?? "").trim().length < 2} onClick={() => settle(q.id, "answer")}>Save answer</Button>
                  )}
                  <Button size="sm" variant="ghost" onClick={() => settle(q.id, "dismiss")}>Remove from list</Button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}

function SettingsCard() {
  const { access } = usePortalAccess();
  const [s, setS] = useState<ChatbotSettings | null>(null);
  const [notice, setNotice] = useState<{ tone: "red" | "green"; text: string } | null>(null);
  useEffect(() => { api<ChatbotSettings>("/customer/chatbot/settings").then(setS); }, []);
  if (!s) return null;

  async function save(next: ChatbotSettings) {
    try {
      const saved = await api<ChatbotSettings>("/customer/chatbot/settings", { method: "PUT", body: next });
      setS(saved);
      setNotice({ tone: "green", text: savedText(saved, "The assistant is live on your website.") });
    } catch (e) {
      setNotice({ tone: "red", text: e instanceof ApiError ? e.message : "Save failed" });
    }
  }

  return (
    <Card title="Assistant settings" actions={
      <label className="flex items-center gap-2 text-sm font-medium">
        <input type="checkbox" className="accent-ube-700" checked={s.enabled} onChange={(e) => save({ ...s, enabled: e.target.checked })} />
        Assistant {s.enabled ? "on" : "off"}
      </label>
    }>
      <div className="grid gap-4">
        <Field label="Greeting"><Input value={s.greeting} onChange={(e) => setS({ ...s, greeting: e.target.value })} /></Field>
        <Field label="When it doesn't know the answer" hint="The assistant never guesses. It says this and offers to take the visitor's details.">
          <Textarea rows={2} value={s.handoff_message} onChange={(e) => setS({ ...s, handoff_message: e.target.value })} />
        </Field>
        <label className="flex min-h-11 items-center gap-2 text-sm">
          <input type="checkbox" className="accent-ube-700" checked={s.collect_leads} onChange={(e) => setS({ ...s, collect_leads: e.target.checked })} />
          {access.features.crm
            ? "Save visitors' names, phones and emails to Customer Inquiries"
            : "Save visitors' names, phones and emails with the chat, under Recent conversations"}
        </label>
        <label className="flex min-h-11 items-center gap-2 text-sm">
          <input type="checkbox" className="accent-ube-700" checked={s.notify_owner} onChange={(e) => setS({ ...s, notify_owner: e.target.checked })} />
          Email me when the assistant answers, gets a question it can&apos;t answer, or collects a contact, and a weekly summary
        </label>
        {notice && <Alert tone={notice.tone}>{notice.text}</Alert>}
        <SiteWaiting site={s} canSave />
        <div><Button onClick={() => save(s)}>Save</Button></div>
      </div>
    </Card>
  );
}

function KnowledgeCard() {
  const [entries, setEntries] = useState<KnowledgeEntry[]>([]);
  const [draft, setDraft] = useState({ title: "", content: "" });
  const [editing, setEditing] = useState<string | null>(null);
  const load = useCallback(() => { api<KnowledgeEntry[]>("/customer/chatbot/knowledge").then(setEntries); }, []);
  useEffect(load, [load]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (editing) await api(`/customer/chatbot/knowledge/${editing}`, { method: "PUT", body: draft });
    else await api("/customer/chatbot/knowledge", { body: draft });
    setDraft({ title: "", content: "" });
    setEditing(null);
    load();
  }

  return (
    <Card title="What the assistant knows" actions={
      <Button size="sm" variant="secondary" onClick={async () => setEntries(await api<KnowledgeEntry[]>("/customer/chatbot/knowledge/rebuild", { body: {} }))}>
        Re-import from website
      </Button>
    }>
      <p className="mb-4 text-sm text-stone-600">Answers come only from this list. It&apos;s built from your website&apos;s FAQ, services and contact details. Add anything else customers often ask.</p>
      <form onSubmit={submit} className="mb-5 grid gap-2 rounded-lg border border-line p-3">
        <Input required placeholder="Question or topic, e.g. Do you deliver?" value={draft.title} onChange={(e) => setDraft({ ...draft, title: e.target.value })} />
        <Textarea required rows={2} placeholder="Answer" value={draft.content} onChange={(e) => setDraft({ ...draft, content: e.target.value })} />
        <div className="flex gap-2">
          <Button type="submit" size="sm">{editing ? "Save changes" : "Add"}</Button>
          {editing && <Button size="sm" variant="ghost" onClick={() => { setEditing(null); setDraft({ title: "", content: "" }); }}>Cancel</Button>}
        </div>
      </form>
      {entries.length === 0 ? <Empty>Nothing yet. Turn the assistant on to import your website content.</Empty> : (
        <ul className="divide-y divide-line">
          {entries.map((e) => (
            <li key={e.id} className="flex items-start justify-between gap-4 py-3 text-sm">
              <div>
                <div className="flex items-center gap-2 font-medium">{e.title}<Badge tone={e.source === "website" ? "gray" : "blue"}>{e.source}</Badge></div>
                <p className="mt-0.5 text-stone-600">{e.content}</p>
              </div>
              <div className="flex shrink-0 gap-2 text-xs">
                <button className="text-stone-600 hover:underline" onClick={() => { setEditing(e.id); setDraft({ title: e.title, content: e.content }); }}>Edit</button>
                <button className="text-red-700 hover:underline" onClick={async () => { await api(`/customer/chatbot/knowledge/${e.id}`, { method: "DELETE" }); load(); }}>Delete</button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

function ConversationsCard() {
  const [list, setList] = useState<Conversation[]>([]);
  const [open, setOpen] = useState<ConversationDetail | null>(null);
  useEffect(() => { api<Conversation[]>("/customer/chatbot/conversations").then(setList); }, []);
  return (
    <Card title="Recent conversations">
      {list.length === 0 ? <Empty>Conversations with website visitors will appear here.</Empty> : (
        <div className="grid gap-4 md:grid-cols-[240px_1fr]">
          <ul className="grid content-start gap-1">
            {list.map((c) => (
              <li key={c.id}>
                <button onClick={async () => setOpen(await api<ConversationDetail>(`/customer/chatbot/conversations/${c.id}`))}
                  className={`w-full rounded-lg px-3 py-2 text-left text-sm hover:bg-stone-50 ${open?.id === c.id ? "bg-ube-50" : ""}`}>
                  <div className="flex items-center justify-between gap-2">
                    <span>{new Date(c.last_message_at).toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" })}</span>
                    {c.lead_captured && <Badge tone="green">left details</Badge>}
                  </div>
                  <div className="text-xs text-stone-500">{c.message_count} messages</div>
                </button>
              </li>
            ))}
          </ul>
          <div className="grid content-start gap-2 rounded-lg bg-stone-50 p-3">
            {open ? open.messages.map((m, i) => (
              <p key={i} className={`max-w-[85%] whitespace-pre-wrap rounded-xl px-3 py-2 text-sm ${m.role === "user" ? "justify-self-end bg-ube-700 text-white" : "justify-self-start bg-white"}`}>
                {m.content}
              </p>
            )) : <p className="text-sm text-stone-500">Select a conversation.</p>}
          </div>
        </div>
      )}
    </Card>
  );
}

function Assistant() {
  const { owner } = usePortalAccess();
  const [answered, setAnswered] = useState(0);
  return (
    <>
      <PageHeader title="Customer Assistant" description="Answers visitors on your website from your own information, day and night. When it doesn't know, it asks you." />
      <div className="grid gap-6">
        <QuestionsCard onAnswered={() => setAnswered((n) => n + 1)} />
        <ConversationsCard />
        {owner && <SettingsCard />}
        {owner && <KnowledgeCard key={answered} />}
        <AssistantUsage />
      </div>
    </>
  );
}

export default function AssistantPage() {
  return <FeatureGate feature="ai_chatbot"><Assistant /></FeatureGate>;
}

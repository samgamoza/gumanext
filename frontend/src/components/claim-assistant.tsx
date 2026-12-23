"use client";

import { useEffect, useRef, useState } from "react";
import { Alert, Button, Input, cx } from "@/components/ui";
import { api, problemMessage } from "@/lib/api";
import type { AssistantReply } from "@/lib/types";
import { BRAND } from "@/lib/brand";

/**
 * Claim assistant (A7c): an AI beside the private draft that answers the owner's doubts. It only answers from
 * the product's own facts and the draft's details, says it's an AI, and passes the owner to a person on request.
 */

interface Turn { role: "owner" | "assistant"; text: string }

const SUGGESTIONS = ["Is it really free?", "What's the catch?", "Can I change the photos?", "What if I don't claim it?"];

export function ClaimAssistant({ token }: { token: string }) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [message, setMessage] = useState("");
  const [session, setSession] = useState<string | null>(null);
  const [handedOff, setHandedOff] = useState(false);
  const [busy, setBusy] = useState<"" | "ask" | "person">("");
  const [error, setError] = useState("");
  const logRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    logRef.current?.scrollTo({ top: logRef.current.scrollHeight, behavior: "smooth" });
  }, [turns]);

  async function send(text: string, person = false) {
    const question = text.trim();
    if (!question && !person) return;
    setBusy(person ? "person" : "ask"); setError("");
    if (question) setTurns((t) => [...t, { role: "owner", text: question }]);
    setMessage("");
    try {
      const reply = await api<AssistantReply>(`/public/start/${token}/assistant`, {
        auth: false, timeoutMs: 30_000,
        body: { message: question, session_token: session, request_person: person },
      });
      setSession(reply.session_token);
      setHandedOff(reply.handed_off);
      setTurns((t) => [...t, { role: "assistant", text: reply.reply }]);
    } catch (err) {
      setError(problemMessage(err));
      if (question) setMessage(question);  // give the question back so it can be resent
      if (question) setTurns((t) => t.slice(0, -1));
    } finally {
      setBusy("");
    }
  }

  const suggestions = SUGGESTIONS.filter((s) => !turns.some((t) => t.text === s));

  return (
    <details className="group rounded-xl border border-line bg-white">
      <summary className="flex cursor-pointer list-none items-center justify-between gap-3 rounded-xl px-5 py-3.5 [&::-webkit-details-marker]:hidden">
        <span>
          <span className="block text-sm font-semibold">Questions? Ask our assistant</span>
          <span className="block text-xs text-stone-600">An AI that answers about cost, claiming and changes</span>
        </span>
        <svg viewBox="0 0 16 16" aria-hidden="true" className="size-4 shrink-0 text-stone-500 transition-transform duration-200 ease-(--ease-out-expo) group-open:rotate-180">
          <path d="M4 6l4 4 4-4" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </summary>

      <div className="grid grid-cols-[minmax(0,1fr)] gap-3 border-t border-line p-5">
        <div ref={logRef} aria-live="polite" className="grid max-h-80 content-start gap-2.5 overflow-y-auto">
          {turns.length === 0 ? (
            <p className="text-sm leading-relaxed text-stone-600">
              I&apos;m an AI assistant. I answer from {BRAND}&apos;s own information about this website, and I&apos;ll
              say so when I don&apos;t know. You can ask for a person at any time.
            </p>
          ) : turns.map((turn, i) => (
            <p key={i} className={cx(
              "gw-enter max-w-[88%] whitespace-pre-line rounded-2xl px-3.5 py-2 text-sm leading-relaxed",
              turn.role === "owner" ? "justify-self-end bg-brand-600 text-white" : "justify-self-start bg-stone-100 text-ink",
            )}>
              <span className="sr-only">{turn.role === "owner" ? "You: " : "Assistant: "}</span>
              {turn.text}
            </p>
          ))}
          {busy === "ask" && <p className="justify-self-start text-xs text-stone-500">The assistant is typing…</p>}
        </div>

        {suggestions.length > 0 && !handedOff && (
          <div className="flex flex-wrap gap-2">
            {suggestions.map((s) => (
              <button key={s} type="button" disabled={!!busy} onClick={() => send(s)}
                className="gw-press min-h-11 rounded-full border border-line px-3.5 text-sm font-medium text-stone-700 hover:bg-stone-50 disabled:opacity-50">
                {s}
              </button>
            ))}
          </div>
        )}

        <form onSubmit={(e) => { e.preventDefault(); send(message); }} className="flex gap-2">
          <label htmlFor="assistant-message" className="sr-only">Your question</label>
          <Input id="assistant-message" value={message} maxLength={1000} placeholder="Type your question"
            autoComplete="off" onChange={(e) => setMessage(e.target.value)} className="min-w-0 flex-1" />
          <Button type="submit" busy={busy === "ask"} disabled={!message.trim() || !!busy}>Send</Button>
        </form>
        <Alert>{error}</Alert>

        {handedOff ? (
          <p className="text-xs text-stone-600">A person from our team has been asked to get in touch with you.</p>
        ) : (
          <Button type="button" variant="ghost" size="sm" busy={busy === "person"} disabled={!!busy}
            onClick={() => send("", true)} className="h-auto! min-h-11 justify-self-start whitespace-normal! py-2">
            Talk to a person
          </Button>
        )}
      </div>
    </details>
  );
}

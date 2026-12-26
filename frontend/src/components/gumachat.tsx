"use client";

import Link from "next/link";
import { type CSSProperties, useEffect, useId, useRef, useState } from "react";
import { Icon } from "@/components/icons";
import { cx } from "@/components/ui";
import { api, problemMessage } from "@/lib/api";
import { BRAND } from "@/lib/brand";
import type { GumaChatReply } from "@/lib/types";

/**
 * GumaChat on the home page: an AI that answers business owners from our own facts and plan prices, and passes them to
 * a person when they ask. It offers English; someone who writes in Tagalog is still answered in Taglish. The conversation lives only in this page: the last few turns go
 * along with each question, and nothing is stored (backend: services/gumachat_service.py).
 */

interface Turn { role: "user" | "assistant"; text: string; action?: GumaChatReply["action"] }

const HELLO: Turn = { role: "assistant", text: `Hi! I'm GumaChat, ${BRAND}'s AI assistant. Ask me about the free website, our plans, or how to claim yours.` };
const SUGGESTIONS = ["Is it really free?", "How much are the plans?", "How do I get a website?"];
const HISTORY = 6; // the most the server takes

export function GumaChat() {
  const id = useId();
  const [open, setOpen] = useState(false);
  const [turns, setTurns] = useState<Turn[]>([HELLO]);
  const [message, setMessage] = useState("");
  const [asking, setAsking] = useState(false); // waiting for their name and number
  const [passedOn, setPassedOn] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const launcher = useRef<HTMLButtonElement>(null);
  const panel = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const log = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    // On a phone, focusing the field would throw the keyboard over the chat before anything is read.
    (window.matchMedia("(pointer: fine)").matches ? input : panel).current?.focus();
  }, [open]);
  useEffect(() => { log.current?.scrollTo({ top: log.current.scrollHeight }); }, [turns, busy, open]);

  function close() {
    setOpen(false);
    requestAnimationFrame(() => launcher.current?.focus({ preventScroll: true }));
  }

  async function send(text: string, person = false) {
    const question = text.trim();
    if (busy || (!question && !person)) return;
    const before = turns;
    setBusy(true); setError(""); setMessage("");
    if (question) setTurns([...before, { role: "user", text: question }]);
    try {
      const reply = await api<GumaChatReply>("/public/gumachat", {
        auth: false, timeoutMs: 45_000,
        body: { message: question, person, history: before.slice(1).slice(-HISTORY).map((t) => ({ role: t.role, text: t.text.slice(0, 1000) })) },
      });
      setTurns((all) => [...all, { role: "assistant", text: reply.reply, action: reply.action }]);
      setAsking(reply.ask_contact);
      if (reply.passed_on) setPassedOn(true);
      if (reply.ask_contact) input.current?.focus();
    } catch (err) {
      setError(problemMessage(err));
      setTurns(before);
      setMessage(question); // give the words back so they can be sent again
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      {/* Round on a phone, so it never lies over the words of the page's own actions. */}
      <button ref={launcher} type="button" aria-expanded={open} aria-controls={id} onClick={() => setOpen(true)}
        className={cx("gw-press fixed bottom-4 right-4 z-10 inline-flex min-h-14 min-w-14 cursor-pointer items-center justify-center gap-2.5 rounded-full border border-white/25 bg-ube-900 font-semibold text-white shadow-[0_0.75rem_2rem_-0.5rem_rgb(2_16_50/0.6)] hover:bg-ube-700 sm:min-h-12 sm:pl-4 sm:pr-5 lg:bottom-6 lg:right-6", open && "invisible")}>
        <Icon name="chat" className="size-6 text-lamp-200 sm:size-5.5" /><span className="max-sm:sr-only">Ask GumaChat</span>
      </button>

      <div ref={panel} id={id} role="dialog" aria-label="GumaChat" tabIndex={-1} hidden={!open}
        onKeyDown={(e) => { if (e.key === "Escape") close(); }}
        className="gw-enter fixed inset-x-0 bottom-0 z-30 flex h-[min(36rem,85dvh)] flex-col overflow-hidden rounded-t-2xl bg-white text-ink shadow-[0_1.5rem_4rem_-0.5rem_rgb(2_16_50/0.55)] outline-none [&[hidden]]:hidden sm:left-auto sm:right-6 sm:w-[25rem] sm:rounded-2xl sm:bottom-6">
        <div className="flex items-center justify-between gap-3 bg-night py-2.5 pl-5 pr-2.5 text-white">
          <div>
            <h2 className="font-display text-lg">GumaChat</h2>
            <p className="text-sm text-ube-100">An AI that answers about {BRAND}</p>
          </div>
          <button type="button" aria-label="Close GumaChat" onClick={close}
            className="inline-flex size-11 cursor-pointer items-center justify-center rounded-md hover:bg-white/15"><Icon name="close" className="size-6" /></button>
        </div>

        <div ref={log} role="log" aria-label="Chat with GumaChat" className="grid flex-1 content-start gap-3 overflow-y-auto overscroll-contain p-4">
          {turns.map((turn, i) => (
            <div key={i} className={cx("gw-enter grid max-w-[88%] gap-2", turn.role === "user" ? "justify-self-end" : "justify-self-start")}>
              <p className={cx("whitespace-pre-line rounded-xl px-4 py-2.5 leading-relaxed [overflow-wrap:anywhere]",
                turn.role === "user" ? "rounded-br-none bg-ube-700 text-white" : "rounded-bl-none bg-ube-50")}>
                <span className="sr-only">{turn.role === "user" ? "You: " : "GumaChat: "}</span>{turn.text}
              </p>
              {turn.action && (
                <Link href={turn.action.href} onClick={() => setOpen(false)}
                  className="gw-press inline-flex min-h-11 items-center justify-self-start rounded-md bg-glow px-4 font-semibold text-white hover:bg-ube-500">{turn.action.label}</Link>
              )}
            </div>
          ))}
          {busy && (
            <p className="flex h-11 items-center gap-1.5 justify-self-start rounded-xl rounded-bl-none bg-ube-50 px-4">
              <span className="sr-only">GumaChat is typing</span>
              {[0, 1, 2].map((i) => <span key={i} aria-hidden="true" style={{ "--i": i } as CSSProperties} className="gw-dot size-2 rounded-full bg-ube-500" />)}
            </p>
          )}
          {turns.length === 1 && !busy && (
            <div role="group" aria-label="Questions to start with" className="flex flex-wrap gap-2">
              {SUGGESTIONS.map((s) => (
                <button key={s} type="button" onClick={() => send(s)}
                  className="gw-press min-h-11 cursor-pointer rounded-md border border-ube-200 px-3.5 text-left font-medium text-ube-900 hover:bg-ube-50">{s}</button>
              ))}
            </div>
          )}
        </div>

        <div className="grid gap-1 border-t border-line px-4 pb-[max(0.5rem,env(safe-area-inset-bottom))] pt-3">
          {error && <p role="alert" className="pb-1 font-medium text-red-700">{error}</p>}
          <form onSubmit={(e) => { e.preventDefault(); send(message, asking); }} className="flex gap-2">
            <label htmlFor={`${id}-message`} className="sr-only">{asking ? "Your name and mobile number or email" : "Your question"}</label>
            <input ref={input} id={`${id}-message`} value={message} maxLength={1000} autoComplete="off" onChange={(e) => setMessage(e.target.value)}
              placeholder={asking ? "Name and number or email" : "Type your question"}
              className="h-12 min-w-0 flex-1 rounded-md border border-stone-400 bg-white px-3.5 text-base placeholder:text-stone-500" />
            <button type="submit" disabled={busy || !message.trim()}
              className="gw-press min-h-12 cursor-pointer rounded-md bg-glow px-5 font-semibold text-white hover:bg-ube-500 disabled:cursor-default disabled:opacity-50">Send</button>
          </form>
          {passedOn
            ? <p className="py-2.5 text-sm text-stone-700">Our team has your details.</p>
            : !asking && <button type="button" disabled={busy} onClick={() => send("", true)}
              className="min-h-11 cursor-pointer justify-self-start text-sm font-semibold text-ube-700 underline underline-offset-4 disabled:opacity-50">Talk to a person</button>}
        </div>
      </div>
    </>
  );
}

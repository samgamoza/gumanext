"use client";

/**
 * Smart business discovery: the owner says what their business does in their own words, and we find its category,
 * ask one question if the words leave it open, and show the website it will get. Or they search or browse.
 * Every path ends in the same place: a category the owner chose, which they can change before sending.
 * Backend: /classification/analyze, /classification/clarify, /taxonomy/* (docs/TAXONOMY.md).
 */

import { useEffect, useId, useRef, useState } from "react";
import { cx } from "@/components/ui";
import { api, problemMessage } from "@/lib/api";
import type { CategoryBrief, CategoryDetail, CategorySearchResult, ClassificationResult, Offering, WebsitePlan } from "@/lib/types";

export interface DiscoveryValue {
  category: CategoryBrief | null;
  secondary: string[];
  description: string;
  runId: string | null;
  offerings: Offering[];
}

export const EMPTY_DISCOVERY: DiscoveryValue = { category: null, secondary: [], description: "", runId: null, offerings: [] };

const input =
  "w-full rounded-xl border border-stone-400 bg-white px-3.5 text-base text-ink placeholder:text-stone-600";
const quiet =
  "inline-flex min-h-11 items-center rounded-lg px-2 text-base font-medium text-ube-700 underline underline-offset-2 hover:text-ube-900";

function Spinner() {
  return <span aria-hidden="true" className="size-4 rounded-full motion-safe:animate-spin border-2 border-current border-t-transparent" />;
}

export function BusinessDiscovery({ value, onChange, businessName, country = "" }: {
  value: DiscoveryValue;
  onChange: (next: DiscoveryValue) => void;
  businessName?: string;
  /** Two-letter code, or "" while it isn't chosen. Types used only in other countries are then listed last. */
  country?: string;
}) {
  const [mode, setMode] = useState<"describe" | "browse">("describe");
  const [text, setText] = useState(value.description);
  const [result, setResult] = useState<ClassificationResult | null>(null);
  const [plan, setPlan] = useState<WebsitePlan | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const describeId = useId();

  function choose(category: CategoryBrief | null, extra: Partial<DiscoveryValue> = {}) {
    onChange({ ...value, category, ...extra });
  }

  async function analyze(e?: React.FormEvent | React.MouseEvent) {
    e?.preventDefault();
    if (busy) return;
    if (text.trim().length < 2) { setError("Tell us a few words about what you sell or do."); return; }
    setBusy(true); setError("");
    try {
      const r = await api<ClassificationResult>("/classification/analyze", {
        auth: false, timeoutMs: 20_000,
        body: { description: text.trim(), business_name: businessName?.trim() || null, ...(country && { country }) },
      });
      take(r, text.trim());
    } catch (err) {
      setError(`${problemMessage(err)} You can also browse the types of business below.`);
    } finally {
      setBusy(false);
    }
  }

  async function answer(question: string, reply: number | string) {
    if (!result) return;
    setBusy(true); setError("");
    try {
      const r = await api<ClassificationResult>("/classification/clarify", {
        auth: false, timeoutMs: 20_000, body: { run_id: result.run_id, question, answer: reply },
      });
      take(r, value.description || text.trim());
    } catch (err) {
      setError(problemMessage(err));
    } finally {
      setBusy(false);
    }
  }

  function take(r: ClassificationResult, description: string) {
    setResult(r);
    setPlan(r.website);
    // Pre-select only what we're sure of; anything less, the owner picks.
    onChange({
      category: r.tier === "high" ? r.primary : null,
      secondary: r.tier === "high" ? r.secondary.map((s) => s.key) : [],
      description, runId: r.run_id, offerings: r.offerings,
    });
  }

  async function pick(category: CategoryBrief) {
    choose(category, { secondary: value.secondary.filter((k) => k !== category.key) });
    if (result?.primary?.key === category.key) { setPlan(result.website); return; }
    setPlan(null);
    try {
      setPlan((await api<CategoryDetail>(`/taxonomy/categories/${category.key}`, { auth: false })).website);
    } catch { /* the page plan is a preview; the choice stands without it */ }
  }

  const choices = result ? [result.primary, ...result.alternatives].filter((c): c is CategoryBrief => !!c) : [];
  const chosenOutsideResult = value.category && !choices.some((c) => c.key === value.category?.key);

  return (
    <div className="grid gap-4">
      {mode === "describe" ? (
        <div className="grid gap-2">
          <label htmlFor={describeId} className="text-sm font-medium text-ink">What does your business do?</label>
          <textarea id={describeId} rows={3} maxLength={2000} value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); void analyze(); } }}
            placeholder="For example: We repair cars and vans, and do oil changes and brakes."
            className={cx(input, "min-h-24 py-3")} aria-describedby={`${describeId}-hint`} />
          <p id={`${describeId}-hint`} className="text-sm text-stone-600">Use your own words. We&apos;ll find the right type.</p>
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <button type="button" onClick={analyze} aria-disabled={busy || undefined} aria-busy={busy || undefined}
              className="gw-press inline-flex h-12 items-center gap-2 rounded-xl border border-transparent bg-glow px-5 text-base font-semibold text-white hover:bg-ube-500 aria-disabled:cursor-progress aria-disabled:opacity-80">
              {busy && <Spinner />}{busy ? "Looking…" : result ? "Check again" : "Find my type of business"}
            </button>
            <button type="button" className={quiet} onClick={() => setMode("browse")}>Or choose from a list</button>
          </div>
        </div>
      ) : (
        <CategoryBrowser key={country} country={country} selected={value.category} onPick={pick} onBack={() => setMode("describe")} />
      )}

      {error && <p role="alert" className="rounded-xl bg-red-50 px-4 py-3 text-base text-red-800 ring-1 ring-red-200">{error}</p>}

      <div aria-live="polite" className="grid gap-4">
        {mode === "describe" && result?.question && (
          <Clarify key={result.run_id} question={result.question} busy={busy} onAnswer={answer} />
        )}

        {mode === "describe" && result && choices.length > 0 && (
          <fieldset className="gw-fade grid gap-2 rounded-2xl bg-paper p-4 ring-1 ring-line">
            <legend className="sr-only">Type of business</legend>
            <p className="text-base font-semibold text-ink">
              {result.tier === "high" ? "We think it's this. Is that right?" : "Which is closest?"}
            </p>
            {choices.map((c) => (
              <label key={c.key} className={cx(
                "flex min-h-12 cursor-pointer items-start gap-3 rounded-xl bg-white px-3.5 py-3 ring-1 transition-shadow",
                value.category?.key === c.key ? "ring-2 ring-ube-700" : "ring-line hover:ring-stone-600/40")}>
                <input type="radio" name="discovery-category" className="mt-1 size-4 accent-ube-700"
                  checked={value.category?.key === c.key} onChange={() => pick(c)} />
                <span>
                  <span className="block font-semibold text-ink">{c.seller_name}</span>
                  <span className="block text-sm text-stone-700">{c.description}</span>
                </span>
              </label>
            ))}
            {result.secondary.length > 0 && value.category && (
              <div className="mt-1 grid gap-1.5">
                <p className="text-sm font-medium text-ink">It also does:</p>
                {result.secondary.filter((s) => s.key !== value.category?.key).map((s) => (
                  <label key={s.key} className="flex min-h-11 cursor-pointer items-center gap-3 text-base text-ink">
                    <input type="checkbox" className="size-4 accent-ube-700" checked={value.secondary.includes(s.key)}
                      onChange={(e) => choose(value.category, {
                        secondary: e.target.checked ? [...value.secondary, s.key] : value.secondary.filter((k) => k !== s.key) })} />
                    {s.seller_name}
                  </label>
                ))}
              </div>
            )}
            <button type="button" className={cx(quiet, "justify-self-start")} onClick={() => setMode("browse")}>None of these? Choose from a list</button>
          </fieldset>
        )}

        {(mode === "browse" || chosenOutsideResult) && value.category && (
          <p className="text-base text-ink">
            Your type of business: <strong className="font-semibold">{value.category.seller_name}</strong>
            {value.category.path.length > 0 && <span className="text-stone-600"> ({value.category.path.join(" › ")})</span>}
          </p>
        )}

        {value.category && <Offerings value={value.offerings} onChange={(offerings) => choose(value.category, { offerings })} />}
        {value.category && plan && <PlanPreview plan={plan} />}
      </div>
    </div>
  );
}

function Clarify({ question, busy, onAnswer }: {
  question: NonNullable<ClassificationResult["question"]>;
  busy: boolean;
  onAnswer: (key: string, reply: number | string) => void;
}) {
  const [reply, setReply] = useState("");
  const id = useId();
  return (
    <div className="gw-fade grid gap-2.5 rounded-2xl bg-ube-50 p-4 ring-1 ring-ube-100">
      <p id={id} className="text-base font-semibold text-ink">{question.prompt}</p>
      {question.kind === "choice" ? (
        <div role="group" aria-labelledby={id} className="grid gap-2 sm:grid-cols-2">
          {question.options.map((label, i) => (
            <button key={label} type="button" disabled={busy} onClick={() => onAnswer(question.key, i)}
              className="gw-press min-h-12 rounded-xl bg-white px-3.5 py-2.5 text-left text-base text-ink ring-1 ring-line hover:ring-stone-600/40 disabled:opacity-60">
              {label}
            </button>
          ))}
        </div>
      ) : (
        <div className="flex gap-2">
          <input aria-labelledby={id} value={reply} maxLength={300} onChange={(e) => setReply(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); if (reply.trim()) onAnswer(question.key, reply.trim()); } }}
            className={cx(input, "h-12")} />
          <button type="button" disabled={busy || !reply.trim()} onClick={() => onAnswer(question.key, reply.trim())}
            className="gw-press h-12 shrink-0 rounded-xl border border-transparent bg-glow px-4 text-base font-semibold text-white hover:bg-ube-500 disabled:opacity-60">
            Continue
          </button>
        </div>
      )}
    </div>
  );
}

function Offerings({ value, onChange }: { value: Offering[]; onChange: (next: Offering[]) => void }) {
  const [draft, setDraft] = useState("");
  const id = useId();
  function add() {
    const name = draft.trim();
    if (!name || value.some((o) => o.name.toLowerCase() === name.toLowerCase())) { setDraft(""); return; }
    onChange([...value, { name: name.slice(0, 120), kind: value[0]?.kind ?? "product" }]);
    setDraft("");
  }
  return (
    <div className="grid gap-2">
      <label htmlFor={id} className="text-sm font-medium text-ink">
        What you sell or offer <span className="font-normal text-stone-600">(optional)</span>
      </label>
      {value.length > 0 && (
        <ul className="flex flex-wrap gap-2">
          {value.map((o) => (
            <li key={o.name} className="inline-flex items-center gap-1 rounded-full bg-stone-100 py-1 pl-3 pr-1 text-base text-ink">
              {o.name}
              <button type="button" aria-label={`Remove ${o.name}`} onClick={() => onChange(value.filter((x) => x !== o))}
                className="-my-1.5 grid size-11 place-items-center rounded-full text-stone-700 hover:bg-line">×</button>
            </li>
          ))}
        </ul>
      )}
      <div className="flex gap-2">
        <input id={id} value={draft} onChange={(e) => setDraft(e.target.value)} maxLength={120}
          onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); add(); } }}
          placeholder="Add another" className={cx(input, "h-12")} />
        <button type="button" onClick={add} className="gw-press h-12 shrink-0 rounded-xl px-4 text-base font-medium text-ink ring-1 ring-line hover:bg-stone-100">Add</button>
      </div>
    </div>
  );
}

function PlanPreview({ plan }: { plan: WebsitePlan }) {
  const available = plan.features.filter((f) => f.available);
  return (
    <div className="gw-fade rounded-2xl p-4 ring-1 ring-line">
      <p className="text-sm font-medium text-ink">Your website will have</p>
      <ol className="mt-2 flex flex-wrap gap-2">
        {plan.pages.map((p) => (
          <li key={p.role} className="rounded-lg bg-white px-2.5 py-1 text-sm text-ink ring-1 ring-line">{p.title}</li>
        ))}
      </ol>
      {available.length > 0 && (
        <p className="mt-2.5 text-sm text-stone-700">Made for your trade: {available.map((f) => f.label.toLowerCase()).join(", ")}.</p>
      )}
    </div>
  );
}

/** Search as you type, or open the list one level at a time. */
function CategoryBrowser({ country, selected, onPick, onBack }: {
  country: string;
  selected: CategoryBrief | null;
  onPick: (c: CategoryBrief) => void;
  onBack: () => void;
}) {
  const [q, setQ] = useState("");
  const [found, setFound] = useState<CategorySearchResult[] | null>(null);
  const [top, setTop] = useState<CategoryBrief[] | null>(null);
  const [open, setOpen] = useState<Record<string, CategoryBrief[] | "loading">>({});
  const [failed, setFailed] = useState(false);
  const searchId = useId();
  const seq = useRef(0);

  useEffect(() => {
    api<CategoryBrief[]>(`/taxonomy/categories?country=${country}`, { auth: false }).then(setTop).catch(() => setFailed(true));
  }, [country]);

  useEffect(() => {
    const term = q.trim();
    if (term.length < 2) { setFound(null); return; }
    const mine = ++seq.current;
    const t = setTimeout(() => {
      api<CategorySearchResult[]>(`/taxonomy/search?country=${country}&q=${encodeURIComponent(term)}`, { auth: false })
        .then((r) => { if (mine === seq.current) setFound(r); })
        .catch(() => { if (mine === seq.current) setFound([]); });
    }, 200);
    return () => clearTimeout(t);
  }, [q, country]);

  async function toggle(c: CategoryBrief) {
    if (open[c.key]) { const next = { ...open }; delete next[c.key]; setOpen(next); return; }
    setOpen({ ...open, [c.key]: "loading" });
    try {
      const kids = await api<CategoryBrief[]>(`/taxonomy/categories?country=${country}&parent=${c.key}`, { auth: false });
      setOpen((o) => ({ ...o, [c.key]: kids }));
    } catch {
      setOpen((o) => { const next = { ...o }; delete next[c.key]; return next; });
      setFailed(true);
    }
  }

  const option = (c: CategoryBrief, note?: string) => (
    <button type="button" onClick={() => onPick(c)} aria-pressed={selected?.key === c.key}
      className={cx("flex min-h-12 w-full flex-col items-start rounded-xl px-3.5 py-2.5 text-left ring-1 transition-shadow",
        selected?.key === c.key ? "bg-white ring-2 ring-ube-700" : "bg-white ring-line hover:ring-stone-600/40")}>
      <span className="font-semibold text-ink">{c.seller_name}</span>
      <span className="text-sm text-stone-700">{note ?? c.description}</span>
    </button>
  );

  return (
    <div className="grid gap-3">
      <div className="flex items-baseline justify-between gap-3">
        <label htmlFor={searchId} className="text-sm font-medium text-ink">Find your type of business</label>
        <button type="button" className={quiet} onClick={onBack}>Describe it instead</button>
      </div>
      <input id={searchId} type="search" value={q} onChange={(e) => setQ(e.target.value)} autoComplete="off"
        placeholder="Try “plumber”, “car repair” or “bakery”" className={cx(input, "h-12")} />
      {failed && <p role="alert" className="text-base text-red-800">We couldn&apos;t load the list. Check your connection and try again.</p>}
      {found !== null ? (
        found.length === 0 ? (
          <p className="text-base text-stone-700">No match. Try another word, or pick &ldquo;Something else&rdquo; from the list.</p>
        ) : (
          <ul className="grid gap-2">
            {found.map((r) => <li key={r.category.key}>{option(r.category, r.category.path.length ? r.category.path.join(" › ") : r.category.description)}</li>)}
          </ul>
        )
      ) : top === null ? (
        <div className="h-24 motion-safe:animate-pulse rounded-xl bg-stone-100" aria-hidden="true" />
      ) : (
        <ul className="grid gap-2">
          {top.map((c) => {
            const kids = open[c.key];
            return (
              <li key={c.key} className="rounded-xl ring-1 ring-line">
                {c.has_children ? (
                  <button type="button" onClick={() => toggle(c)} aria-expanded={!!kids}
                    className="flex min-h-12 w-full items-center justify-between gap-3 rounded-xl bg-white px-3.5 py-2.5 text-left">
                    <span>
                      <span className="block font-semibold text-ink">{c.seller_name}</span>
                      <span className="block text-sm text-stone-700">{c.examples.slice(0, 3).join(", ")}</span>
                    </span>
                    <span aria-hidden="true" className={cx("text-stone-600 transition-transform", kids && "rotate-90")}>›</span>
                  </button>
                ) : option(c)}
                {kids === "loading" && <div className="m-3 h-12 motion-safe:animate-pulse rounded-xl bg-stone-100" aria-hidden="true" />}
                {Array.isArray(kids) && (
                  <ul className="grid gap-2 border-t border-line p-3">
                    {kids.map((k) => <li key={k.key}>{option(k)}</li>)}
                    <li>{option(c, "None of the above fits exactly")}</li>
                  </ul>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}

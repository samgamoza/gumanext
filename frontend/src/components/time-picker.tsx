"use client";

import { useEffect, useState } from "react";
import { Alert, Button, Field, Input } from "@/components/ui";
import { api, problemMessage } from "@/lib/api";
import type { Slot } from "@/lib/types";

const isoDay = (d: Date) => d.toLocaleDateString("en-CA"); // 2026-12-24

/** Pick a day, then one of its free times. Only times the calendar offers can be chosen. `day` is where it starts. */
export function TimePicker({ slotsPath, day: first, min, max, note, action, busy, auth = true, onPick }: {
  slotsPath: string; day: string; min?: string; max?: string; note?: string; action: string; busy: boolean; auth?: boolean; onPick: (start: string) => void;
}) {
  const [day, setDay] = useState(first);
  const [slots, setSlots] = useState<Slot[] | null>(null);
  const [chosen, setChosen] = useState<string | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!day) return;
    let current = true;
    setSlots(null);
    setChosen(null);
    setError("");
    api<Slot[]>(`${slotsPath}?date=${day}`, { auth, timeoutMs: 15_000 })
      .then((s) => { if (current) setSlots(s); })
      .catch((e) => { if (current) setError(problemMessage(e)); });
    return () => { current = false; };
  }, [day, slotsPath, auth]);

  return (
    <div className="grid gap-3 rounded-lg border border-line bg-stone-50 p-3">
      <Field label="New day"><Input type="date" className="w-48" min={min ?? isoDay(new Date())} max={max} value={day} onChange={(e) => setDay(e.target.value)} /></Field>
      {note && <p className="text-sm text-stone-600">{note}</p>}
      {error && <Alert>{error}</Alert>}
      <div role="group" aria-label="Free times" className="flex flex-wrap gap-2">
        {!slots && !error && <p className="text-sm text-stone-600">Looking for free times…</p>}
        {slots?.length === 0 && <p className="text-sm text-stone-600">Nothing free on this day. Try another one.</p>}
        {slots?.map((s) => (
          <button key={s.start} type="button" aria-pressed={chosen === s.start} onClick={() => setChosen(s.start)}
            className={`min-h-11 rounded-lg border px-3 text-sm font-medium tabular-nums ${chosen === s.start ? "border-ube-700 bg-ube-700 text-white" : "border-line bg-white hover:bg-stone-50"}`}>
            {s.label}
          </button>
        ))}
      </div>
      <div><Button size="sm" busy={busy} disabled={!chosen} onClick={() => chosen && onPick(chosen)}>{action}</Button></div>
    </div>
  );
}

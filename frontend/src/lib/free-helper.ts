"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";

/**
 * Whether a claimed free site gets the website assistant switched on (the backend's FREE_AI_HELPER_ENABLED).
 * Public copy that says a free site answers its customers may say so only while this is true, so it starts false
 * and stays false if the answer can't be loaded: the wording then describes only what is certain.
 */
let known: boolean | null = null;
let pending: Promise<boolean> | null = null;

function load(): Promise<boolean> {
  pending ??= api<{ free_ai_helper: boolean }>("/public/features", { auth: false, timeoutMs: 10_000 })
    .then((r) => (known = !!r.free_ai_helper))
    .catch(() => (known = false));
  return pending;
}

export function useFreeHelper(): boolean {
  const [on, setOn] = useState(known ?? false);
  useEffect(() => {
    let live = true;
    load().then((value) => { if (live) setOn(value); });
    return () => { live = false; };
  }, []);
  return on;
}

"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import { cx } from "@/components/ui";

/** The shell screen over what is behind it. `open` is how far it has slid aside, 0 to 100. */
function Sash({ open, glide, handle }: { open: number; glide: boolean; handle?: ReactNode }) {
  return (
    <div className={cx("absolute inset-0", glide && "sash-glide")} style={{ transform: `translateX(${open}%)` }}>
      <div className="capiz size-full border-l-[10px] border-ube-900" />
      {handle}
    </div>
  );
}

/** A still window, slid open by a set amount. */
export function StillWindow({ open, children, className }: { open: number; children: ReactNode; className?: string }) {
  return (
    <div className={cx("relative overflow-hidden rounded-lg border-8 border-ube-900 bg-white", className)}>
      {children}
      <Sash open={open} glide={false} />
    </div>
  );
}

/** A window to slide open: by dragging the screen, or with the arrow keys. It opens most of the way by itself, once. */
export function SlidingWindow({ children, className, label }: { children: ReactNode; className?: string; label: string }) {
  const [open, setOpen] = useState(0);
  const [held, setHeld] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const timer = window.setTimeout(() => setOpen(74), 450);
    return () => window.clearTimeout(timer);
  }, []);
  const follow = (x: number) => {
    const r = box.current?.getBoundingClientRect();
    if (r) setOpen(Math.round(Math.min(96, Math.max(0, ((x - r.left) / r.width) * 100))));
  };
  return (
    <div ref={box} className={cx("group relative overflow-hidden bg-white", className)}>
      {children}
      <Sash open={open} glide={!held} />
      <input type="range" min={0} max={96} value={open} aria-label={label} onChange={(e) => setOpen(Number(e.target.value))} className="peer sr-only" />
      <div
        className={cx("sash absolute inset-y-0 z-10 -ml-6 w-16 cursor-ew-resize", !held && "motion-safe:transition-[left] motion-safe:duration-[1100ms] motion-safe:ease-[cubic-bezier(0.22,0.9,0.3,1)]", "peer-focus-visible:outline-3 peer-focus-visible:-outline-offset-4 peer-focus-visible:outline-lamp-200")}
        style={{ left: `${open}%` }}
        onPointerDown={(e) => { e.currentTarget.setPointerCapture(e.pointerId); setHeld(true); }}
        onPointerMove={(e) => held && follow(e.clientX)}
        onPointerUp={() => setHeld(false)} onPointerCancel={() => setHeld(false)}>
        <span aria-hidden="true" className="absolute left-[18px] top-1/2 grid h-24 w-[22px] -translate-y-1/2 place-items-center rounded-full bg-lamp-200 text-ube-900 shadow-[0_2px_10px_rgb(27_10_42/0.45)]">
          <svg viewBox="0 0 14 14" className="size-3.5"><path d="M5 3 1.500 7 5 11M9 3l3.500 4L9 11" fill="none" stroke="currentColor" strokeWidth="1.800" strokeLinecap="round" strokeLinejoin="round" /></svg>
        </span>
      </div>
    </div>
  );
}

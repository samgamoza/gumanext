"use client";

import type { ReactNode } from "react";
import { StepHeading } from "@/components/step-heading";
import { Button, cx } from "@/components/ui";

/** A placeholder block in the shape of the content that's on its way. */
export function Bone({ className }: { className?: string }) {
  return <div aria-hidden="true" className={cx("rounded-lg bg-stone-200/70 motion-safe:animate-pulse", className)} />;
}

/** Wraps a skeleton so screen readers hear what is loading instead of nothing. */
export function Loading({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div role="status" aria-live="polite">
      <span className="sr-only">{label}</span>
      {children}
    </div>
  );
}

/**
 * A load that failed. With onRetry it offers to try again (network and server problems); without it the
 * message stands alone (an expired or wrong link, where retrying can't help).
 */
export function LoadProblem({ title, message, onRetry }: { title: string; message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="rounded-xl border border-line bg-white p-5">
      <StepHeading as="h1" title={title}>{title}</StepHeading>
      <p className="mt-3 text-base leading-relaxed text-stone-700">{message}</p>
      {onRetry && (
        <Button variant="secondary" className="mt-4" onClick={onRetry}>Try again</Button>
      )}
    </div>
  );
}

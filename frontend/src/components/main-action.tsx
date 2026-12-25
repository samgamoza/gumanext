import Link from "next/link";
import type { ButtonHTMLAttributes, ComponentProps } from "react";
import { cx } from "@/components/ui";

/**
 * The one main action on a claim page, in the gateway's blue. A button or a link, always this look.
 *
 * The transparent border is for high-contrast mode: colours are replaced there, and the border is what keeps the
 * button looking like one.
 */
const look = "gw-press inline-flex min-h-12 items-center justify-center gap-2 rounded-md border border-transparent bg-glow px-5 py-2 text-center text-base font-semibold text-white hover:bg-ube-500 aria-disabled:cursor-progress aria-disabled:opacity-60";

/** While busy it ignores presses but stays focusable: `disabled` would drop a keyboard user back to the top. */
export function MainButton({ busy = false, onClick, className, ...props }: ButtonHTMLAttributes<HTMLButtonElement> & { busy?: boolean }) {
  return (
    <button {...props} aria-busy={busy || undefined} aria-disabled={busy || undefined} className={cx(look, "w-full", className)}
      onClick={(e) => { if (busy) e.preventDefault(); else onClick?.(e); }} />
  );
}

export function MainLink({ className, ...props }: ComponentProps<typeof Link>) {
  return <Link prefetch={false} {...props} className={cx(look, className)} />;
}

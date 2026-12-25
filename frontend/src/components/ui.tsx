"use client";

import { useId, useState } from "react";
import type { ButtonHTMLAttributes, CSSProperties, InputHTMLAttributes, ReactNode, SelectHTMLAttributes, TextareaHTMLAttributes } from "react";

export function cx(...classes: (string | false | null | undefined)[]) {
  return classes.filter(Boolean).join(" ");
}

type Variant = "primary" | "secondary" | "ghost" | "danger";

const VARIANTS: Record<Variant, string> = {
  primary: "border border-transparent bg-glow text-white hover:bg-ube-500 disabled:opacity-50",
  secondary: "bg-white text-ube-800 border border-ube-200 hover:bg-ube-50 disabled:opacity-50",
  ghost: "text-ink hover:bg-stone-100 disabled:opacity-50",
  danger: "bg-white text-red-700 border border-red-200 hover:bg-red-50 disabled:opacity-50",
};

export function Button({
  variant = "primary",
  size = "md",
  busy,
  className,
  children,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; size?: "sm" | "md"; busy?: boolean }) {
  return (
    <button
      {...props}
      disabled={props.disabled || busy}
      className={cx(
        "gw-press inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-md font-semibold",
        // Phones get a 44px target at either size; owners use these screens on their phones.
        size === "sm" ? "h-9 px-4 text-sm max-sm:h-11" : "h-11 px-5 text-[0.9375rem]",
        VARIANTS[variant],
        className,
      )}
    >
      {busy && <span aria-hidden="true" className="size-3.5 motion-safe:animate-[spin_0.6s_linear_infinite] rounded-full border-2 border-current border-t-transparent" />}
      {children}
    </button>
  );
}

/** `waiting`: the lit pane, only for what the owner has to act on. */
export function Card({ title, actions, children, className, waiting }: {
  title?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string; waiting?: boolean;
}) {
  return (
    <section className={cx("min-w-0 break-words rounded-lg border", waiting ? "border-lamp-200 bg-lamp-100" : "border-line bg-white", className)}>
      {(title || actions) && (
        <header className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 px-5 pt-5 sm:px-6">
          <h2 className="font-display text-base font-semibold">{title}</h2>
          <div className="flex min-w-0 items-center gap-2">{actions}</div>
        </header>
      )}
      <div className="p-5 sm:px-6">{children}</div>
    </section>
  );
}

export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="grid gap-1.5 text-sm">
      <span className="font-medium">{label}</span>
      {children}
      {hint && <span className="text-[0.8125rem] text-stone-600">{hint}</span>}
    </label>
  );
}

const inputClass =
  "w-full rounded-md border border-line bg-white px-3 py-2 text-sm placeholder:text-stone-500 focus:border-ube-700 focus:outline-none";

export function Input(props: InputHTMLAttributes<HTMLInputElement>) {
  const base = props.className?.match(/\bw-/) ? inputClass.replace("w-full ", "") : inputClass;
  return <input {...props} className={cx(base, "h-10", props.className)} />;
}

/** A password with a way to check what was typed. */
export function PasswordField({ label, ...props }: InputHTMLAttributes<HTMLInputElement> & { label: string }) {
  const id = useId();
  const [shown, setShown] = useState(false);
  return (
    <div className="grid gap-1.5 text-sm">
      <label htmlFor={id} className="font-medium">{label}</label>
      <div className="relative">
        <Input {...props} id={id} type={shown ? "text" : "password"} className="pr-20" />
        <button type="button" aria-pressed={shown} aria-controls={id} onClick={() => setShown(!shown)}
          className="absolute inset-y-0 right-0 min-h-11 min-w-16 rounded-md px-3 font-semibold text-ube-700 hover:text-ube-900">{shown ? "Hide" : "Show"}</button>
      </div>
    </div>
  );
}

export function Textarea(props: TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return <textarea {...props} className={cx(inputClass, props.className)} />;
}

export function Select(props: SelectHTMLAttributes<HTMLSelectElement>) {
  // Callers may set their own width; inputClass's w-full would otherwise win the cascade.
  const base = props.className?.match(/\bw-/) ? inputClass.replace("w-full ", "") : inputClass;
  return <select {...props} className={cx(base, "h-10", props.className)} />;
}

const TONES: Record<string, string> = {
  green: "bg-ube-100 text-ube-900 ring-ube-200",
  amber: "bg-lamp-200 text-ube-900 ring-lamp-200",
  red: "bg-red-50 text-red-700 ring-red-200",
  blue: "bg-white text-ink ring-stone-400",
  gray: "bg-stone-100 text-stone-700 ring-stone-200",
};

const STATUS_TONE: Record<string, keyof typeof TONES> = {
  published: "green", approved: "green", claimed: "green", active: "green", succeeded: "green",
  completed: "green", generated: "blue", blueprint_ready: "blue", profiled: "blue", scored: "blue",
  pending_verification: "amber", manual_review: "amber", draft: "gray", discovered: "gray",
  unpublished: "gray", paused: "gray", archived: "gray", expired: "gray",
  failed: "red", rejected: "red",
  running: "blue", queued: "gray", cancelled: "amber", blocked: "red", allow: "green", redacted: "amber",
};

export function Badge({ children, tone }: { children: ReactNode; tone?: keyof typeof TONES }) {
  const key = tone ?? STATUS_TONE[String(children)] ?? "gray";
  return (
    <span className={cx("inline-flex items-center whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset", TONES[key])}>
      {typeof children === "string" ? children.replaceAll("_", " ") : children}
    </span>
  );
}

export function Stat({ label, value, hint }: { label: string; value: ReactNode; hint?: string }) {
  return (
    <div className="rounded-lg border border-line bg-white p-4">
      <div className="text-sm font-medium text-stone-600">{label}</div>
      <div className="mt-1.5 font-display text-xl tabular-nums text-ube-900">{value}</div>
      {hint && <div className="mt-0.5 text-xs text-stone-500">{hint}</div>}
    </div>
  );
}

export function Alert({ tone = "red", children }: { tone?: "red" | "green" | "amber"; children: ReactNode }) {
  if (!children) return null;
  const styles = { red: "border-red-200 bg-red-50 text-red-800", green: "border-ube-200 bg-ube-50 text-ube-900", amber: "border-amber-200 bg-amber-50 text-amber-900" };
  return <div role="status" className={cx("gw-fade rounded-lg border px-3.5 py-2.5 text-sm", styles[tone])}>{children}</div>;
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="rounded-lg border border-dashed border-line px-4 py-10 text-center text-sm text-stone-500">{children}</div>;
}

/** `stack`: on phones each row becomes a card, titled by its first cell, with its buttons in view. For lists of
 * records; leave it off where people compare figures down a column. */
export function Table({ head, children, stack }: { head: string[]; children: ReactNode; stack?: boolean }) {
  // The headings go to the stylesheet (.gw-stack), which prints each one beside its value.
  const labels = stack ? Object.fromEntries(head.map((h, i) => [`--h${i + 1}`, JSON.stringify(h)])) : undefined;
  return (
    <div className="overflow-x-auto">
      <table className={cx("w-full text-left text-sm", stack && "gw-stack")} style={labels as CSSProperties}
        data-actions={stack && head.at(-1) === "" ? "" : undefined}>
        <thead>
          <tr className="border-b border-line text-sm text-stone-600">
            {head.map((h) => (
              <th key={h} className="whitespace-nowrap px-3 py-2.5 font-medium">{h}</th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-line">{children}</tbody>
      </table>
    </div>
  );
}

export function Td({ children, className }: { children?: ReactNode; className?: string }) {
  return <td className={cx("px-3 py-2.5 align-middle", className)}>{children}</td>;
}

export function ScoreBar({ value }: { value: number | null }) {
  if (value === null) return <span className="text-stone-500">—</span>;
  const color = value >= 80 ? "bg-ube-700" : value >= 60 ? "bg-amber-400" : "bg-stone-300";
  return (
    <div className="flex items-center gap-2">
      <div className="h-1.5 w-16 overflow-hidden rounded-full bg-stone-100">
        <div className={cx("h-full rounded-full", color)} style={{ width: `${value}%` }} />
      </div>
      <span className="tabular-nums text-stone-700">{value}</span>
    </div>
  );
}

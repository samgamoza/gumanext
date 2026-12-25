import { cx } from "@/components/ui";

/** The one set of line icons, 20 by 20. Always beside words, never instead of them, so they are hidden from screen readers. */
const PATHS = {
  home: "M3 9.5 10 3l7 6.5V17h-4.5v-4.5h-5V17H3z",
  site: "M2.5 4h15v12h-15zM2.5 7.5h15M5 5.8h.01",
  mail: "M3 4h14v12H3zM3 5l7 6 7-6",
  chat: "M3 4h14v9.5H9L5.5 17v-3.5H3zM7 8.8h.01M10 8.8h.01M13 8.8h.01",
  calendar: "M3 4.5h14V17H3zM3 8.5h14M7 2.5v4M13 2.5v4",
  repeat: "M16.5 10a6.5 6.5 0 1 1-2-4.7M16.5 2.5v3.8h-3.8",
  chart: "M3 17h14M5.5 14v-4M10 14V5M14.5 14V8",
  card: "M2.5 5h15v10.5h-15zM2.5 8.5h15M5.5 12.5h3",
  sliders: "M3 6h7M14 6h3M3 14h3M10 14h7M12 4v4M8 12v4",
  note: "M4 3h12v14H4zM7 7h6M7 10h6M7 13h3",
  people: "M10 6.5a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0M2.5 16a5 5 0 0 1 10 0M12.5 4.2a2.5 2.5 0 0 1 0 4.6M14.5 11.5a5 5 0 0 1 3 4.5",
  menu: "M3 5.5h14M3 10h14M3 14.5h14",
  close: "m5 5 10 10M15 5 5 15",
} as const;
export type IconName = keyof typeof PATHS;

export function Icon({ name, className }: { name: IconName; className?: string }) {
  return <svg viewBox="0 0 20 20" aria-hidden="true" className={cx("size-5 shrink-0", className)} fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d={PATHS[name]} /></svg>;
}

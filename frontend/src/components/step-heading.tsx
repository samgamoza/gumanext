"use client";

import { type ReactNode, useEffect, useRef } from "react";
import { cx } from "@/components/ui";
import { BRAND } from "@/lib/brand";

/**
 * Names the browser tab after the state on screen, and puts the page's own title back when that state ends. Next.js
 * can write the page's title after this has run, so ours is held until then. On the way to another page the title is
 * already that page's, and is left alone.
 */
export function usePageTitle(title: string | undefined) {
  useEffect(() => {
    if (!title) return;
    const ours = `${title} · ${BRAND}`;
    let pageTitle = document.title;
    const hold = () => {
      if (document.title === ours) return;
      pageTitle = document.title;
      document.title = ours;
    };
    hold();
    const watcher = new MutationObserver(hold);
    watcher.observe(document.head, { childList: true, subtree: true, characterData: true });
    return () => {
      watcher.disconnect();
      if (document.title === ours) document.title = pageTitle;
    };
  }, [title]);
}

/**
 * The heading of a step that replaces the one before it. The button that was pressed is gone by then, so with `focus`
 * the heading takes the focus: a screen reader says where the owner is now, and Tab carries on from there. Leave
 * `focus` off for whatever is on screen when the page first loads.
 */
export function StepHeading({ as: Tag = "h2", focus = false, title, className, children }: {
  as?: "h1" | "h2"; focus?: boolean; title?: string; className?: string; children: ReactNode;
}) {
  const ref = useRef<HTMLHeadingElement>(null);
  const takeFocus = useRef(focus);
  useEffect(() => {
    if (!takeFocus.current) return;
    ref.current?.focus({ preventScroll: true });
    ref.current?.scrollIntoView({ block: "nearest" });
  }, []);
  usePageTitle(title);
  return (
    <Tag ref={ref} tabIndex={-1} className={cx("scroll-my-24 text-balance font-display font-bold", className ?? "text-2xl tracking-[-0.015em]")}>
      {children}
    </Tag>
  );
}

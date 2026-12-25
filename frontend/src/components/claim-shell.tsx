import type { ReactNode } from "react";
import { BrandLogo } from "@/components/logo";
import { Gateway } from "@/components/scenes";
import { cx } from "@/components/ui";

/**
 * Every page of the claim journey: the owner arrives in the gateway, and what they came for stands in its light.
 * `title` is said in the gateway itself; without one the gateway is a doorway above the first card.
 * `overlap`: from which width the content rises into the gateway (text that has no card of its own can't).
 */
export function ClaimShell({ width, aside, title, overlap = "always", children }: {
  width: string; aside?: ReactNode; title?: ReactNode; overlap?: "always" | "lg"; children: ReactNode;
}) {
  return (
    <div className="theme-gn theme-claim relative pb-10">
      <header className={cx("absolute inset-x-0 top-0 z-10 mx-auto flex min-h-[4.5rem] flex-wrap items-center justify-between gap-x-3 px-5 text-white", width)}>
        <BrandLogo on="dark" />
        {/* On its own dark ground: the arches move behind it. */}
        {aside && <div className="shrink-0 whitespace-nowrap rounded-full bg-night/80 px-3">{aside}</div>}
      </header>
      <main>
        <div className="gateway gateway-band relative isolate overflow-hidden rounded-b-[1.75rem] text-white lg:rounded-b-[2.5rem]">
          <div aria-hidden="true" className="absolute inset-0 -z-10">
            {/* The light is right of the middle, beside a title. With no title, a wider picture puts it over the card. */}
            <div className={cx("absolute inset-y-0 right-0", title ? "left-0" : "-left-[104%]")}><Gateway /></div>
            {title && <div className="absolute inset-0 bg-[linear-gradient(180deg,rgb(4_20_60/0.7),rgb(4_20_60/0.84)_6rem)] lg:bg-[linear-gradient(90deg,rgb(4_20_60/0.86)_0_30%,rgb(4_20_60/0.66)_55%,rgb(4_20_60/0.1)_78%)]" />}
          </div>
          <div className={cx("gw-arrive mx-auto px-5", width, title ? cx("pt-20 lg:pt-28", overlap === "always" ? "pb-28 lg:pb-36" : "pb-9 lg:pb-36") : "h-[max(15rem,32svh)]")}>{title}</div>
        </div>
        <div className={cx("relative mx-auto px-5", width, !title ? "-mt-20" : overlap === "always" ? "-mt-20 lg:-mt-24" : "mt-9 lg:-mt-24")}>{children}</div>
      </main>
    </div>
  );
}

/** A claim page's headline, in the gateway. */
export const claimTitle = "font-display text-[1.75rem] leading-[1.14] text-balance sm:text-4xl lg:text-[2.75rem] lg:leading-[1.1]";

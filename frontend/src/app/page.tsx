"use client";

import Image from "next/image";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useId, useRef, useState } from "react";
import { display } from "@/components/landing-font";
import { LandingGlobe } from "@/components/landing-globe";
import { ChatDemo, EditDemo, Jeepney, PlanFinder, SampleReveal, TradeBuilder } from "@/components/landing-play";
import { BrandLogo } from "@/components/logo";
import { cx } from "@/components/ui";
import { api } from "@/lib/api";
import { useFreeHelper } from "@/lib/free-helper";
import type { Plan } from "@/lib/types";
import { BRAND, SITE_DOMAIN } from "@/lib/brand";

// What is said about the AI assistant depends on whether a claimed free site really gets it (see useFreeHelper).
const LIVE_BODY = "Once you claim it, your site goes online at its own address. Claiming is free.";
const LIVE_BODY_WITH_HELPER = `${LIVE_BODY} Its assistant starts answering visitors straight away.`;

const STOPS = [
  { key: "built", title: "Built", body: "We put your site together from your public listing: your name, what you offer, your town and how to reach you." },
  { key: "shown", title: "Shown to you", body: "You get a private link by text or email. Only someone with that link can see the site." },
  { key: "claimed", title: "Claimed", body: "You check the details, fix anything that's wrong, and confirm it's you with a code sent to your phone or email." },
  { key: "live", title: "Live", body: LIVE_BODY },
] as const;

/** The phrase our first text uses for the site (backend: outreach.sequence.pitch_variables), so the sample matches. */
const sitePitch = (helper: boolean) => helper ? "a free website that answers your customers for you" : "a free website for your business";

function questions(helper: boolean) {
  return [
  { q: "Why did you make a website for my business?", a: `${BRAND} makes websites for local businesses that customers can't find online yet. We put yours together from public business listings and directories.` },
  { q: "Is it really free?", a: helper
    ? "Yes. Claiming your website is free, and so is keeping it. It comes with an assistant that answers your visitors, up to a monthly allowance of conversations. Bookings, automatic follow-ups and your own domain are paid plans you can choose later, or never."
    : "Yes. Claiming your website is free, and so is keeping it. Bookings, automatic follow-ups and your own domain are paid plans you can choose later, or never." },
  { q: "What can I add later?", a: "Bookings, a customer list, automatic follow-ups, and an assistant with no monthly limit. Your free website stays yours if you never add anything." },
  { q: "What does the AI assistant do?", a: helper
    ? "It answers visitors' questions on your website, day and night, using only the details you confirmed and any answers you add. When it doesn't know, it says so and asks for a phone number or email, which it passes on to you. It tells visitors it is an automated assistant, and you can switch it off at any time."
    : "It answers visitors' questions on your website using only the details you confirmed and any answers you add. When it doesn't know, it says so and asks for a phone number or email, which it passes on to you. You can turn it on from your account once you've claimed your website." },
  { q: "Who can see it before I claim it?", a: "If we sent you a private link, only people with that link can see your preview. It goes online only when you claim it." },
  { q: "The details are wrong. Can I change them?", a: "Yes. You can correct your name, services, hours and contact details before you claim, and edit anything afterwards from your phone." },
  { q: "What if I'm not interested?", a: "You don't need to do anything. To stop our messages, reply STOP to a text, or use the unsubscribe link at the bottom of any email we sent you." },
  ];
}

/** What owners run into, what we can take over, and the plan that covers it (backend: domains/billing/plans.py).
 *  List only what is built. While free sites have no assistant at claim, the owner has to turn it on. */
function problems(helper: boolean) {
  const free = helper ? "Free, up to a monthly allowance" : "Free, once you turn it on";
  return [
    { when: "\u201cOpen po ba kayo?\u201d Again and again.", help: "Your site's assistant answers from the details you confirmed.", plan: free },
    { when: "An order comes in while your hands are full.", help: "The assistant takes their name and number for you.", plan: free },
    { when: "Customers want to book after you close.", help: "Your website takes the booking.", plan: "Business" },
    { when: "You forget who asked about what.", help: "Every customer is kept in one list.", plan: "Business" },
    { when: "Someone asks, then goes quiet.", help: "A follow-up is sent for you.", plan: "Business" },
  ];
}

const SITE_SUFFIX = new RegExp(`\\.${SITE_DOMAIN.replace(/\./g, "\\.")}.*$`);

function toSlug(value: string) {
  return value.trim().toLowerCase().replace(/^https?:\/\//, "").replace(SITE_SUFFIX, "").replace(/\/.*$/, "");
}

const mangoButton = "inline-flex h-14 shrink-0 items-center justify-center rounded-xl bg-mango-400 px-6 text-base font-semibold text-night-950 gw-press hover:bg-mango-300";

/** The real primary action: look up a site by its address on the site domain. */
function FindForm({ onName }: { onName?: (name: string) => void }) {
  const router = useRouter();
  const id = useId();
  const [value, setValue] = useState("");
  const [hint, setHint] = useState("");

  return (
    <form
      className="w-full max-w-xl"
      onSubmit={(e) => {
        e.preventDefault();
        const slug = toSlug(value);
        if (!slug) { setHint("Type your business name as it appears in the address we sent you."); return; }
        router.push(`/claim/${encodeURIComponent(slug)}`);
      }}
    >
      <label htmlFor={id} className="mb-2 block text-sm font-medium text-dawn-200">Your website address</label>
      <div className="flex flex-col gap-2.5 sm:flex-row">
        <div className="flex h-14 w-full items-center rounded-xl border-2 border-transparent bg-dawn-50 px-4 transition-colors focus-within:border-mango-400 sm:flex-1">
          <input
            id={id}
            value={value}
            onChange={(e) => { setValue(e.target.value); onName?.(e.target.value); setHint(""); }}
            placeholder="your-business"
            autoCapitalize="none"
            autoCorrect="off"
            spellCheck={false}
            aria-describedby={hint ? `${id}-hint` : undefined}
            className="h-full min-w-0 flex-1 bg-transparent text-base text-night-950 caret-night-700 placeholder:text-night-500 focus:outline-none"
          />
          <span className="shrink-0 text-base text-night-600">.{SITE_DOMAIN}</span>
        </div>
        <button type="submit" className={mangoButton}>Find My Website</button>
      </div>
      {hint && <p id={`${id}-hint`} role="alert" className="mt-2 text-sm text-mango-300">{hint}</p>}
    </form>
  );
}

/** The text an owner receives, and the site its link opens. The screenshot is real. */
function HeroPhone({ className }: { className?: string }) {
  const helper = useFreeHelper();
  const scene = useRef<HTMLElement>(null);
  useEffect(() => {
    const node = scene.current;
    if (!node || !("IntersectionObserver" in window)) return;
    const observer = new IntersectionObserver(([entry]) => node.classList.toggle("gw-paused", !entry.isIntersecting), { threshold: 0.5 });
    observer.observe(node);
    return () => observer.disconnect();
  }, []);

  return (
    <figure ref={scene} className={className}>
      <div className="w-[15rem] shrink-0 rounded-[2rem] border-[6px] border-night-950 bg-night-950 shadow-[0_24px_48px_-16px_rgb(0_0_0/0.85)] ring-1 ring-white/15 lg:w-[17rem]">
        <div className="relative aspect-[390/844] overflow-hidden rounded-[1.5rem] bg-[#efefef]">
          <div className="flex items-center justify-center border-b border-night-950/10 bg-white/80 py-[7%] text-xs font-semibold text-night-800">{BRAND}</div>
          <div className="gw-bubble mx-[6%] mt-[8%] rounded-2xl rounded-bl-sm bg-white px-[7%] py-[6%] text-[0.8125rem] leading-snug text-night-900 shadow-sm">
            Hi Kusina ni Aling Rosa! We made {sitePitch(helper)}. See it and claim it:
          </div>
          <Image src="/examples/kusina-ni-aling-rosa-phone.png" width={780} height={1688} priority sizes="17rem"
            alt={`The homepage ${BRAND} generated for Kusina ni Aling Rosa, a sample carinderia listing in San Fernando, Pampanga`}
            className="gw-site absolute inset-0 size-full object-cover object-top" />
          <span className="gw-tap absolute left-1/2 top-[61%] -ml-4 size-8 rounded-full border-2 border-mango-400" />
        </div>
      </div>
      <figcaption className="text-sm leading-relaxed text-dawn-300">
        The text we send, and the site it opens. Real output, made for a sample listing.
      </figcaption>
    </figure>
  );
}

/** What each stop of the route produces, drawn as the thing itself. All of it is sample content. */
function StopArtifact({ stop, play }: { stop: (typeof STOPS)[number]["key"]; play: boolean }) {
  const helper = useFreeHelper();
  const land = play && "gw-land"; // each piece lands as its stop is reached
  if (stop === "built") {
    return (
      <ul className="flex flex-wrap gap-2 text-sm" aria-label="What goes into a site">
        {["Kusina ni Aling Rosa", "Carinderia", "San Fernando, Pampanga", "Mobile number", "Open 6am to 8pm", "Lutong bahay"].map((chip, i) => (
          <li key={chip} style={{ animationDelay: `${i * 90}ms` }} className={cx("rounded-full bg-night-700 px-3 py-1.5 text-dawn-50 ring-1 ring-white/10", land)}>{chip}</li>
        ))}
      </ul>
    );
  }
  if (stop === "shown") {
    return (
      <div className={cx("max-w-sm origin-bottom-left rounded-2xl rounded-bl-md bg-dawn-50 px-4 py-3 text-sm leading-relaxed text-night-900", land)}>
        Hi Kusina ni Aling Rosa! We made {sitePitch(helper)}. See it and claim it:{" "}
        <span className="font-medium text-night-600 underline">{SITE_DOMAIN}/start/…</span> Reply STOP to opt out.
      </div>
    );
  }
  if (stop === "claimed") {
    return (
      <div>
        <div className="text-sm text-dawn-300">Your code</div>
        <div className="mt-2 flex gap-2 font-display text-xl font-bold tabular-nums" aria-label="Sample six-digit code">
          {"482913".split("").map((digit, i) => (
            <span key={i} style={{ animationDelay: `${300 + i * 160}ms` }} className={cx("grid h-12 w-full max-w-10 place-items-center rounded-lg bg-night-700 text-dawn-50 ring-1 ring-white/10", land)}>{digit}</span>
          ))}
        </div>
      </div>
    );
  }
  return (
    <div className="flex max-w-sm items-center gap-3 rounded-xl bg-dawn-50 px-4 py-3 text-sm text-night-900">
      <span className="size-2.5 shrink-0 rounded-full bg-mango-400" aria-hidden="true" />
      <span className="min-w-0 truncate font-medium">your-business.{SITE_DOMAIN}</span>
      <span style={{ animationDelay: "500ms" }} className={cx("ml-auto shrink-0 rounded-full bg-mango-400 px-2 py-0.5 text-xs font-medium text-night-950", land)}>Online</span>
    </div>
  );
}

/** The route: four signed stops on one line. It runs one lap on its own once it is in view, then waits for
 *  the visitor; a tap or the arrow keys take over at any time. All four panels share one cell, so the card
 *  never changes height. */
function Route({ helper }: { helper: boolean }) {
  const [active, setActive] = useState(0);
  const [auto, setAuto] = useState(true);
  const [seen, setSeen] = useState(false);
  const [instant, setInstant] = useState(false);
  const [back, setBack] = useState(false); // which way the jeepney faces
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const node = ref.current;
    if (!node || !("IntersectionObserver" in window)) return;
    const observer = new IntersectionObserver(([entry]) => setSeen(entry.isIntersecting), { threshold: 0.5 });
    observer.observe(node);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    if (!auto || !seen || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const timer = window.setTimeout(() => {
      if (active === STOPS.length - 1) setAuto(false);  // one lap, then it rests on "Live"
      else setActive(active + 1);
    }, 7000);
    return () => window.clearTimeout(timer);
  }, [auto, seen, active]);

  const go = (index: number) => {
    const next = (index + STOPS.length) % STOPS.length;
    setBack(next < active);
    setInstant(true); // a key press is answered at once, with no animation
    setActive(next);
    setAuto(false);
    document.getElementById(`route-tab-${STOPS[next].key}`)?.focus();
  };

  return (
    <div ref={ref} className="rounded-3xl bg-night-800 p-5 ring-1 ring-white/10 sm:p-8 lg:p-10">
      <Jeepney stop={active} back={back} instant={instant} />
      <div role="tablist" aria-label="From built to live" className="relative grid grid-cols-4 gap-1.5 sm:gap-3">
        <span aria-hidden="true" className="absolute left-[12.5%] right-[12.5%] top-1/2 -mt-px h-0.5 rounded bg-night-600" />
        <span aria-hidden="true" style={{ transform: `scaleX(${active / (STOPS.length - 1)})` }}
          className={cx("absolute left-[12.5%] right-[12.5%] top-1/2 -mt-px h-0.5 origin-left rounded bg-mango-400 transition-transform ease-(--ease-out-expo)", instant ? "duration-0" : "duration-[400ms]")} />
        {STOPS.map((s, i) => (
          <button key={s.key} role="tab" type="button" aria-selected={i === active} aria-controls={`route-panel-${s.key}`} id={`route-tab-${s.key}`}
            tabIndex={i === active ? 0 : -1}
            onClick={() => { setInstant(false); setBack(i < active); setActive(i); setAuto(false); }}
            onKeyDown={(e) => {
              if (e.key === "ArrowRight") { e.preventDefault(); go(i + 1); }
              if (e.key === "ArrowLeft") { e.preventDefault(); go(i - 1); }
            }}
            className={cx(
              "gw-press relative flex min-h-12 items-center justify-center rounded-full px-2 text-center text-sm font-semibold leading-tight ring-2 sm:text-base",
              i === active ? "bg-mango-400 text-night-950 ring-mango-400"
                : i < active ? "bg-night-800 text-dawn-50 ring-mango-400 hover:bg-night-700"
                : "bg-night-800 text-dawn-300 ring-night-600 hover:text-dawn-50 hover:ring-night-500",
            )}>
            {s.title}
          </button>
        ))}
      </div>
      <div className="mt-8 grid grid-cols-[minmax(0,1fr)] border-t border-white/10 pt-8">
        {STOPS.map((s, i) => (
          <div key={s.key} id={`route-panel-${s.key}`} role="tabpanel" aria-labelledby={`route-tab-${s.key}`} aria-hidden={i !== active}
            className={cx("col-start-1 row-start-1 grid grid-cols-[minmax(0,1fr)] gap-6 transition-[opacity,filter] ease-(--ease-out-expo) lg:grid-cols-2 lg:items-center lg:gap-12", instant ? "duration-0" : "duration-200",
              i === active ? "opacity-100" : "pointer-events-none invisible opacity-0 blur-sm")}>
            <p className="max-w-md text-lg leading-relaxed text-dawn-200">{s.key === "live" && helper ? LIVE_BODY_WITH_HELPER : s.body}</p>
            <StopArtifact stop={s.key} play={seen && i === active && !instant} />
          </div>
        ))}
      </div>
    </div>
  );
}

/** What an owner's inbox looks like once customers start writing. Sample messages. Shown while free sites have no assistant. */
function InboxDemo() {
  const messages = [
    { from: "Maria", text: "Open po ba kayo sa Linggo?", when: "2 min ago", fresh: true },
    { from: "Jun", text: "Pwede mag-order ng 20 packed lunch para bukas?", when: "1 hr ago", fresh: true },
    { from: "Liza", text: "Salamat, ang sarap ng kare-kare!", when: "Yesterday", fresh: false },
  ];
  return (
    <div className="gw-night rounded-2xl bg-night-900 p-2 text-dawn-50">
      <ul className="divide-y divide-white/10" aria-label="Sample customer messages">
        {messages.map((m) => (
          <li key={m.from} className="flex items-start gap-3 px-3 py-3.5">
            <span className={cx("mt-1.5 size-2 shrink-0 rounded-full", m.fresh ? "bg-mango-400" : "bg-night-600")} aria-hidden="true" />
            <div className="min-w-0 flex-1">
              <div className="flex items-baseline justify-between gap-3">
                <span className="font-semibold text-dawn-50">{m.from}</span>
                <span className="shrink-0 text-xs text-dawn-400">{m.when}</span>
              </div>
              <p className="mt-0.5 text-sm leading-relaxed text-dawn-200">{m.text}</p>
            </div>
          </li>
        ))}
      </ul>
      <p className="px-3 pb-2 pt-1 text-xs text-dawn-400">Sample messages.</p>
    </div>
  );
}

const h2 = "font-display text-4xl font-bold leading-[1.05] tracking-[-0.025em] text-balance sm:text-5xl";

export default function Home() {
  const [plans, setPlans] = useState<Plan[]>([]);
  const [plansFailed, setPlansFailed] = useState(false);
  const helper = useFreeHelper();  // whether a claimed free site really gets the assistant: gates what we promise

  const [sunday, setSunday] = useState(true);  // the sample shop's Sunday, shared by the editor and the assistant
  const [closing, setClosing] = useState("");  // the name typed in the closing band, said back in its headline

  const loadPlans = useCallback(() => {
    setPlansFailed(false);
    api<Plan[]>("/billing/plans", { auth: false, timeoutMs: 15_000 }).then(setPlans).catch(() => setPlansFailed(true));
  }, []);
  useEffect(loadPlans, [loadPlans]);

  return (
    <div id="top" className={cx(display.variable, "gw-landing min-h-dvh overflow-x-clip bg-night-900 text-dawn-50 selection:bg-mango-400 selection:text-night-950")}>
      <header className="sticky top-3 z-30 mx-auto max-w-6xl px-3 sm:px-5">
        <div className="flex items-center justify-between gap-2 rounded-2xl bg-night-950 py-2 pl-3 pr-2 sm:pl-4 ring-1 ring-white/15">
          <span className="max-sm:[&_img]:h-[22px] max-sm:[&_img]:w-auto max-[22rem]:[&_img]:h-[17px]"><BrandLogo on="dark" /></span>
          <nav aria-label="Main" className="flex items-center gap-1 text-sm font-medium text-dawn-50">
            <a href="#free-websites" className="hidden min-h-11 items-center rounded-lg px-3 hover:bg-white/10 lg:inline-flex">Free Websites</a>
            <a href="#ai-for-business" className="hidden min-h-11 items-center rounded-lg px-3 hover:bg-white/10 lg:inline-flex">AI for Business</a>
            <a href="#how-it-works" className="hidden min-h-11 items-center rounded-lg px-3 hover:bg-white/10 lg:inline-flex">How It Works</a>
            <a href="#samples" className="hidden min-h-11 items-center rounded-lg px-3 hover:bg-white/10 lg:inline-flex">Examples</a>
            <Link href="/login" className="inline-flex min-h-11 items-center whitespace-nowrap rounded-lg px-2.5 hover:bg-white/10 sm:px-3">Sign In</Link>
            <a href="#find" className="gw-press inline-flex min-h-11 items-center whitespace-nowrap rounded-xl bg-dawn-50 px-3.5 text-night-950 hover:bg-dawn-200 sm:px-4">Find<span className="max-[26rem]:hidden">&nbsp;my website</span><span className="min-[26rem]:hidden">&nbsp;mine</span></a>
          </nav>
        </div>
      </header>

      <main>
        {/* Hero: the offer and the real lookup over a dim, slowly swaying globe, with the text an owner receives. */}
        <section className="relative isolate">
          <LandingGlobe />
          <div className="mx-auto grid max-w-6xl grid-cols-[minmax(0,1fr)] gap-x-14 gap-y-12 px-5 pb-24 pt-10 md:pt-16 lg:grid-cols-[minmax(0,1fr)_17rem] lg:items-center lg:pb-28">
            <div>
              <h1 className="gw-lettering font-display text-[min(3.4rem,14vw)] font-extrabold leading-[0.95] tracking-[-0.02em] text-balance sm:text-[4.5rem] lg:text-[6rem]">
                Your business website is already built. <span className="mt-3 block text-[0.55em]">Claim it free.</span>
              </h1>
              <p className="mt-6 max-w-lg text-lg leading-relaxed text-dawn-200">
                <strong className="font-semibold text-dawn-50">
                  {helper ? "Get your business online for free with a website that answers customer questions." : "Get your business online for free."}
                </strong>
              </p>
              <p className="mt-3 max-w-lg text-lg leading-relaxed text-dawn-200">
                When you&apos;re ready, {BRAND} can help with bookings, follow-ups, and everyday tasks using AI.
              </p>
              <div id="find" className="mt-8 scroll-mt-28">
                <FindForm />
                <p className="mt-3 max-w-lg text-sm leading-relaxed text-dawn-300">Got a text or an email from us? The address is in it. Nobody else can see your site until you say so.</p>
                <div className="mt-6 flex flex-wrap items-center gap-3">
                  <Link href="/get-started" className="inline-flex min-h-12 items-center rounded-xl px-5 text-base font-semibold text-dawn-50 ring-2 ring-inset ring-white/25 gw-press hover:bg-white/5 hover:ring-white/40">
                    Get a Free Website
                  </Link>
                  <a href="#samples" className="inline-flex min-h-12 items-center rounded-xl px-4 text-base font-semibold text-dawn-200 underline decoration-white/30 decoration-2 underline-offset-4 hover:text-dawn-50">See examples</a>
                </div>
              </div>
            </div>
            <HeroPhone className="flex flex-col gap-4" />
          </div>
        </section>

        {/* Who it is for: name your shop, tap your trade, and see one built. */}
        <section id="free-websites" aria-labelledby="towns-heading" className="gw-day scroll-mt-16 bg-night-800 py-16 text-dawn-50 lg:py-20">
          <div className="mx-auto grid max-w-6xl gap-4 px-5 lg:grid-cols-2 lg:items-end">
            <h2 id="towns-heading" className={h2}>Get your business website free.</h2>
            <p className="max-w-md text-base leading-relaxed text-dawn-200 lg:justify-self-end">
              We look for businesses with no website, build each one a site, and tell the owner. We&apos;re starting in the Philippines.
            </p>
          </div>
          <TradeBuilder />
        </section>

        {/* Two ways in, one route. */}
        <section id="how-it-works" className="mx-auto max-w-6xl scroll-mt-24 px-5 py-20 lg:py-28">
          <div className="grid gap-10 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)] lg:items-end">
            <h2 className={h2}>Two ways to get your website</h2>
            <div className="grid gap-8 sm:grid-cols-2">
              <div>
                <h3 className="font-display text-xl font-bold">We found you</h3>
                <p className="mt-2 text-base leading-relaxed text-dawn-200">We saw your business in a public listing but couldn&apos;t find its website. So we built one and sent you a private link.</p>
                <a href="#find" className="mt-3 inline-flex min-h-11 items-center font-semibold text-mango-400 underline-offset-4 hover:underline">Find my website</a>
              </div>
              <div>
                <h3 className="font-display text-xl font-bold">You asked us</h3>
                <p className="mt-2 text-base leading-relaxed text-dawn-200">Tell us your business name and town. We build the site and email you the link to claim it.</p>
                <Link href="/get-started" className="mt-3 inline-flex min-h-11 items-center font-semibold text-mango-400 underline-offset-4 hover:underline">Get a free website</Link>
              </div>
            </div>
          </div>
          <div className="mt-12"><Route helper={helper} /></div>
        </section>

        {/* What owners do with it, shown working. */}
        <section className="gw-day bg-night-800 py-20 text-dawn-50 lg:py-28">
          <div className="mx-auto grid max-w-6xl gap-16 px-5 lg:gap-24">
            <div className="grid items-center gap-8 lg:grid-cols-2 lg:gap-16">
              <div>
                <h2 className={h2}>Change it yourself, on your phone</h2>
                <p className="mt-5 max-w-md text-lg leading-relaxed text-dawn-200">Edit your name, your menu or services, your hours and your photos whenever you like. You don&apos;t have to call us or install anything.</p>
              </div>
              <EditDemo helper={helper} sunday={sunday} onSunday={setSunday} />
            </div>
            <div className="grid items-center gap-8 lg:grid-cols-2 lg:gap-16">
              <div className="lg:order-2">
                <h2 className={h2}>{helper ? "It answers customers while you work" : "Customers can call or write to you"}</h2>
                <p className="mt-5 max-w-md text-lg leading-relaxed text-dawn-200">
                  {helper
                    ? "A visitor asks about your hours on Sunday night. Your site answers from the details you confirmed. If it can't answer, it asks for their number and passes it to you. Every site also has a call button and a message form."
                    : "Every site has a call button and a message form. Inquiries land in one place, so a question on Sunday night is waiting for you on Monday morning."}
                </p>
              </div>
              {helper ? <ChatDemo sunday={sunday} /> : <InboxDemo />}
            </div>
          </div>
        </section>

        {/* The proof we actually have: real generated sites, labelled as samples. */}
        <section id="samples" className="scroll-mt-24 py-20 lg:py-28">
          <div className="mx-auto grid max-w-6xl gap-4 px-5 lg:grid-cols-2 lg:items-end">
            <h2 className={h2}>What a site looks like</h2>
            <p className="max-w-md text-base leading-relaxed text-dawn-200 lg:justify-self-end">We build each site from the business&apos;s own name, services and town. We made these three from sample listings to show you what yours could look like.</p>
          </div>
          <SampleReveal />
        </section>

        {/* What it can take off an owner's hands, problem first, then the plans with live prices from the API. */}
        <section id="ai-for-business" className="mx-auto max-w-6xl scroll-mt-24 px-5 pb-20 lg:pb-28">
          <h2 className={cx(h2, "max-w-4xl")}>Let {BRAND} handle repetitive customer questions while you focus on your business.</h2>
          <p className="mt-5 max-w-md text-lg leading-relaxed text-dawn-200">Start with the free website. Add more only when you need it.</p>
          <ul className="mt-10 divide-y divide-white/10 border-y border-white/10">
            {problems(helper).map((p) => (
              <li key={p.when} className="grid gap-x-8 gap-y-1.5 py-5 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)_14rem] lg:items-baseline">
                <h3 className="font-display text-xl font-bold leading-snug">{p.when}</h3>
                <p className="text-base leading-relaxed text-dawn-200">{p.help}</p>
                <p className="text-base font-medium text-mango-400">{p.plan}</p>
              </li>
            ))}
          </ul>
          {(plans.length > 0 || plansFailed) && (plansFailed ? (
            <div role="alert" className="mt-8 flex flex-wrap items-center gap-x-4 gap-y-3 text-base text-dawn-200">
              <span>We couldn&apos;t load our plans just now. Claiming your website is free.</span>
              <button type="button" onClick={loadPlans} className="gw-press inline-flex min-h-11 items-center rounded-lg px-4 font-semibold text-mango-400 ring-1 ring-white/15 hover:bg-white/5">Try again</button>
            </div>
          ) : (
            <PlanFinder plans={plans} />
          ))}
        </section>

        {/* The owner's questions. */}
        <section id="questions" className="gw-day scroll-mt-24 bg-night-800 py-20 text-dawn-50 lg:py-28">
          <div className="mx-auto grid max-w-6xl gap-10 px-5 lg:grid-cols-[minmax(0,0.8fr)_minmax(0,1.2fr)]">
            <div>
              <h2 className={h2}>Got a message from us?</h2>
              <p className="mt-4 max-w-sm text-base leading-relaxed text-dawn-200">Answers to what you may be wondering about.</p>
            </div>
            <div className="divide-y divide-white/10 border-y border-white/10">
              {questions(helper).map((item) => (
                <details key={item.q} className="group">
                  <summary className="flex min-h-14 cursor-pointer list-none items-center justify-between gap-4 py-4 text-lg font-semibold [&::-webkit-details-marker]:hidden">
                    {item.q}
                    <svg viewBox="0 0 16 16" aria-hidden="true" className="size-5 shrink-0 text-dawn-50 transition-transform duration-300 ease-(--ease-out-expo) group-open:rotate-45">
                      <path d="M8 3v10M3 8h10" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" />
                    </svg>
                  </summary>
                  <p className="mb-5 max-w-xl rounded-2xl rounded-tl-sm bg-night-700 px-5 py-4 text-base leading-relaxed text-dawn-50">{item.a}</p>
                </details>
              ))}
            </div>
          </div>
        </section>

        {/* Close with the same real action, on the logo's ribbon. */}
        <section className="px-3 py-16 sm:px-5 lg:py-24">
          <div className="relative isolate mx-auto grid max-w-6xl grid-cols-[minmax(0,1fr)] gap-8 overflow-hidden rounded-[2rem] bg-night-700 px-6 py-14 sm:px-10 lg:grid-cols-2 lg:items-end lg:px-14 lg:py-20">
            <svg aria-hidden="true" viewBox="0 0 1200 420" preserveAspectRatio="xMidYMid slice" className="absolute inset-0 -z-10 size-full">
              <rect width="1200" height="420" fill="#1f1f1f" />
              <path className="gw-ribbon" d="M-40 300 C 220 120, 420 120, 640 260 S 1060 420, 1260 180 L 1260 460 L -40 460 Z" fill="#2e2e2e" />
              <path className="gw-ribbon max-lg:hidden" d="M-40 60 C 160 -40, 360 20, 470 170 C 560 290, 420 400, 300 460 L -40 460 Z" fill="#3a3a3a" />
              <path className="gw-ribbon max-lg:hidden" d="M300 460 C 420 400, 560 290, 470 170 C 600 250, 700 330, 760 460 Z" fill="#343434" />
            </svg>
            <h2 className="font-display text-4xl font-bold leading-[1.02] tracking-[-0.03em] text-balance [overflow-wrap:anywhere] sm:text-5xl">Is {closing.trim().slice(0, 32) || "your business"} already on {BRAND}?</h2>
            <div>
              <FindForm onName={setClosing} />
              <p className="mt-4 text-base text-white">
                Not yet?{" "}
                <Link href="/get-started" className="font-semibold text-white underline decoration-mango-400 decoration-2 underline-offset-4">Get a free website</Link>
              </p>
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t border-white/10 bg-night-950">
        <div className="mx-auto grid max-w-6xl gap-12 px-5 pb-10 pt-14 md:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)_minmax(0,1.2fr)] md:gap-10">
          <div>
            <BrandLogo on="dark" size="lg" priority={false} />
            <p className="mt-4 font-display text-lg font-bold tracking-[-0.01em]">The Next Step for Every Business.</p>
            <p className="mt-2 max-w-xs text-base leading-relaxed text-dawn-200">Helping small businesses get online and grow through practical AI automation.</p>
          </div>
          <nav aria-labelledby="footer-owners">
            <h2 id="footer-owners" className="text-sm font-semibold text-dawn-50">For business owners</h2>
            <ul className="mt-2 grid">
              {[["#find", "Find My Website"], ["/get-started", "Get a Free Website"], ["#ai-for-business", "AI for Business"],
                ["#how-it-works", "How It Works"], ["#samples", "Examples"],
                ["#questions", "Questions and answers"], ["/login", "Sign in to manage your site"]].map(([href, label]) => (
                <li key={href}>
                  <a href={href} className="-mx-2 inline-flex min-h-11 items-center rounded-md px-2 text-base text-dawn-200 underline-offset-4 hover:text-dawn-50 hover:underline">{label}</a>
                </li>
              ))}
            </ul>
          </nav>
          <div className="self-start rounded-xl bg-night-800 p-5 ring-1 ring-white/10">
            <h2 className="text-sm font-semibold text-dawn-50">Not interested?</h2>
            <p className="mt-2 text-sm leading-relaxed text-dawn-200">You don&apos;t need to do anything. To stop our messages, reply STOP to a text, or use the unsubscribe link at the bottom of any email we sent you.</p>
          </div>
        </div>
        <div className="border-t border-white/10">
          <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-x-6 gap-y-2 px-5 py-4 text-sm text-dawn-400">
            <p>© {new Date().getFullYear()} {BRAND}, part of Guma One</p>
            <div className="flex gap-x-4">
              {[["/privacy", "Privacy"], ["/terms", "Terms"]].map(([href, label]) => (
                <a key={href} href={href} className="-mx-2 inline-flex min-h-11 items-center rounded-md px-2 text-dawn-200 underline-offset-4 hover:text-dawn-50 hover:underline">{label}</a>
              ))}
            </div>
            <a href="#top" className="-mx-2 inline-flex min-h-11 items-center gap-1.5 rounded-md px-2 font-medium text-dawn-200 hover:text-dawn-50">
              Back to top
              <svg viewBox="0 0 16 16" aria-hidden="true" className="size-4"><path d="M8 13V3M3.5 7.5 8 3l4.5 4.5" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" /></svg>
            </a>
          </div>
        </div>
      </footer>
    </div>
  );
}

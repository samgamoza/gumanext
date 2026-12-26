"use client";

import Image from "next/image";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { type CSSProperties, useCallback, useEffect, useId, useRef, useState } from "react";
import { GumaChat } from "@/components/gumachat";
import { Icon, type IconName } from "@/components/icons";
import { BrandLogo } from "@/components/logo";
import { Gateway } from "@/components/scenes";
import { StepScene } from "@/components/step-scenes";
import { cx } from "@/components/ui";
import { api } from "@/lib/api";
import { BRAND, SITE_DOMAIN } from "@/lib/brand";
import { useFreeHelper } from "@/lib/free-helper";
import type { Plan } from "@/lib/types";

// What is said about the AI assistant depends on whether a claimed free site really gets it (see useFreeHelper).
const LIVE_BODY = "Once you claim it, your site goes online at its own address. Claiming is free.";
const LIVE_BODY_WITH_HELPER = `${LIVE_BODY} Its assistant starts answering visitors straight away.`;

const STOPS = [
  { key: "built", title: "Built", body: "We put your site together from your public listing: your name, what you offer, your town and how to reach you." },
  { key: "shown", title: "Shown to you", body: "You get a private link by email or text. Only someone with that link can see the site." },
  { key: "claimed", title: "Claimed", body: "You check the details, fix anything that's wrong, and confirm it's you by email or with a code sent to your phone." },
  { key: "live", title: "Live", body: LIVE_BODY },
] as const;

function questions(helper: boolean) {
  return [
  { q: "Why did you make a website for my business?", a: `${BRAND} makes websites for local businesses that customers can't find online yet. We put yours together from public business listings and directories.` },
  { q: "Is it really free?", a: helper
    ? "Yes. Claiming your website is free, and so is keeping it. It comes with an assistant that answers your visitors, up to a monthly allowance of conversations. Bookings, automatic follow-ups and your own domain are paid plans you can choose later, or never."
    : "Yes. Claiming your website is free, and so is keeping it. Bookings, automatic follow-ups and your own domain are paid plans you can choose later, or never." },
  { q: "What's the catch?", a: `There isn't one. ${BRAND} earns money when owners choose a paid plan, and you never have to. We don't ask for card or bank details to claim a website.` },
  { q: "What can I add later?", a: "Bookings, a customer list, automatic follow-ups, and an assistant with no monthly limit. Your free website stays yours if you never add anything." },
  { q: "What does the AI assistant do?", a: helper
    ? "It answers visitors' questions on your website, day and night, using only the details you confirmed and any answers you add. When it doesn't know, it says so and asks for a phone number or email, which it passes on to you. It tells visitors it is an automated assistant, and you can switch it off at any time."
    : "It answers visitors' questions on your website using only the details you confirmed and any answers you add. When it doesn't know, it says so and asks for a phone number or email, which it passes on to you. You can turn it on from your account once you've claimed your website." },
  { q: "Who can see it before I claim it?", a: "If we sent you a private link, only people with that link can see your preview. It goes online only when you claim it." },
  { q: "The details are wrong. Can I change them?", a: "Yes. You can correct your name, services, hours and contact details before you claim, and edit anything afterwards from your phone." },
  { q: "What if I'm not interested?", a: "You don't need to do anything. To stop our messages, use the unsubscribe link at the bottom of any email we sent you, or reply STOP to a text." },
  ];
}

/** What owners run into and what we can take over, under the plan that covers it (backend: domains/billing/plans.py).
 *  List only what is built. While free sites have no assistant at claim, the owner has to turn it on. */
function problems(helper: boolean): { plan: string; items: { icon: IconName; when: string; help: string }[] }[] {
  return [
    { plan: helper ? "Free, up to a monthly allowance" : "Free, once you turn it on", items: [
      { icon: "chat", when: "\u201cAre you open today?\u201d Again and again.", help: "Your site's assistant answers from the details you confirmed." },
      { icon: "note", when: "Someone asks about a job while your hands are full.", help: "The assistant takes their name and number for you." },
    ] },
    { plan: "With the Business plan", items: [
      { icon: "calendar", when: "Customers want to book after you close.", help: "Your website takes the booking." },
      { icon: "people", when: "You forget who asked about what.", help: "Every customer is kept in one list." },
      { icon: "repeat", when: "Someone asks, then goes quiet.", help: "A follow-up is sent for you." },
    ] },
  ];
}

const SITE_SUFFIX = new RegExp(`\\.${SITE_DOMAIN.replace(/\./g, "\\.")}.*$`);

function toSlug(value: string) {
  return value.trim().toLowerCase().replace(/^https?:\/\//, "").replace(SITE_SUFFIX, "").replace(/\/.*$/, "")
    // From here on, the way the server names a site (backend: normalization.slugify), so a business name finds it too.
    .normalize("NFKD").replace(/[^ -~]/g, "").replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 63).replace(/-+$/, "");
}

const press = "gw-press inline-flex min-h-13 items-center justify-center rounded-md px-6 text-base font-semibold";
const action = `${press} bg-glow text-white hover:bg-ube-500`;
const h1 = "font-display text-[clamp(2rem,8.9vw,3.25rem)] leading-[1.08] lg:text-[clamp(2.9rem,min(4.5vw,8vh),4.25rem)] lg:leading-[1.04]";
// Always a clear step below h1: the page has one headline.
const h2 = "font-display text-[1.625rem] leading-[1.18] sm:text-4xl sm:leading-[1.14] lg:text-[clamp(2.1rem,3.1vw,3.25rem)] lg:leading-[1.12]";
const lead = "max-w-2xl text-lg leading-relaxed lg:text-xl lg:leading-relaxed";

/** The place of a thing among its neighbours, for movement that goes along the row. */
const nth = (i: number) => ({ "--i": i }) as CSSProperties;

const LINKS = [["#samples", "Examples"], ["#how-it-works", "How It Works"], ["#ai-for-business", "AI for Business"], ["#plans", "Plans"], ["#questions", "Questions"]] as const;

/** Clear over the gateway, solid once the page moves. It offers the main action when the form has scrolled away. */
function SiteHeader() {
  const [solid, setSolid] = useState(false);
  const [past, setPast] = useState(false);
  const [open, setOpen] = useState(false); // the menu on phones and tablets
  const toggle = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    const onScroll = () => setSolid(window.scrollY > 8);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    const form = new IntersectionObserver(([e]) => setPast(!e.isIntersecting && e.boundingClientRect.top < 0));
    form.observe(document.querySelector("#find form")!);
    return () => { window.removeEventListener("scroll", onScroll); form.disconnect(); };
  }, []);
  useEffect(() => {
    if (!open) return;
    const close = (e: KeyboardEvent) => { if (e.key === "Escape") { setOpen(false); toggle.current?.focus(); } };
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, [open]);
  const item = "min-h-11 items-center rounded-md px-4 hover:bg-white/15";
  return (
    <header className={cx("sticky top-0 z-20 text-white transition-colors duration-200", (solid || open) && "bg-night")}>
      <div className="mx-auto flex h-[4.5rem] max-w-[90rem] items-center justify-between gap-3 px-5 lg:h-20 lg:px-8">
        <BrandLogo on="dark" />
        <nav aria-label="Main" className="flex items-center font-medium">
          {LINKS.map(([href, label]) => <a key={href} href={href} className={cx("hidden lg:inline-flex", item)}>{label}</a>)}
          <Link href="/login" className={cx("inline-flex font-semibold max-[359px]:hidden", item)}>Sign In</Link>
          {past && <a href="#find" className="gw-press gw-fade ml-3 hidden min-h-11 items-center rounded-md bg-glow px-5 font-semibold hover:bg-ube-500 sm:inline-flex">Find My Website</a>}
          <button ref={toggle} type="button" aria-expanded={open} aria-controls="site-menu" aria-label="Menu" onClick={() => setOpen(!open)}
            className="-mr-2 ml-1 inline-flex size-11 items-center justify-center rounded-md hover:bg-white/15 lg:hidden"><Icon name={open ? "close" : "menu"} className="size-6" /></button>
        </nav>
      </div>
      <div id="site-menu" hidden={!open} className="gw-enter absolute inset-x-0 top-full h-[calc(100dvh-4.5rem)] overflow-y-auto border-t border-white/15 bg-night px-5 pb-6 pt-2 lg:hidden" onClick={(e) => { if ((e.target as HTMLElement).closest("a")) setOpen(false); }}>
        <ul className="divide-y divide-white/15">
          {[...LINKS, ["/login", "Sign In"] as const].map(([href, label]) => <li key={href}><a href={href} className="flex min-h-13 items-center text-lg font-medium">{label}</a></li>)}
        </ul>
        <a href="#find" className={cx(action, "mt-4 w-full")}>Find My Website</a>
      </div>
    </header>
  );
}

/** The real primary action: look up a site by its address on the site domain. `onAddress` hears it as it is typed. */
function FindForm({ onAddress }: { onAddress: (slug: string) => void }) {
  const router = useRouter();
  const id = useId();
  const [value, setValue] = useState("");
  const [hint, setHint] = useState("");
  return (
    <form className="w-full max-w-lg" onSubmit={(e) => {
      e.preventDefault();
      const slug = toSlug(value);
      if (!slug) { setHint("Type your business name as it appears in the address we sent you."); return; }
      router.push(`/claim/${encodeURIComponent(slug)}`);
    }}>
      <label htmlFor={id} className="mb-2 block font-semibold">Your website address</label>
      <div className="flex h-14 items-center rounded-md border border-ube-900 bg-white px-4 text-ink focus-within:outline-3 focus-within:outline-offset-2 focus-within:outline-lamp-200">
        <input id={id} value={value} placeholder="your-business" autoCapitalize="none" autoCorrect="off" spellCheck={false}
          onChange={(e) => { setValue(e.target.value); onAddress(toSlug(e.target.value)); setHint(""); }}
          aria-describedby={hint ? `${id}-hint` : undefined}
          className="h-full min-w-0 flex-1 bg-transparent text-lg placeholder:text-stone-500 focus:outline-none" />
        <span className="shrink-0 text-stone-600">.{SITE_DOMAIN}</span>
      </div>
      {hint && <p id={`${id}-hint`} role="alert" className="mt-2 font-semibold text-lamp-200">{hint}</p>}
      <button type="submit" className={cx(action, "mt-3 w-full sm:w-auto")}>Find My Website</button>
    </form>
  );
}

const SAMPLES = [
  { slug: "dela-cruz-auto-repair", name: "Dela Cruz Auto Repair", what: "A car repair shop" },
  { slug: "sunrise-dental-care", name: "Sunrise Dental Care", what: "A dental clinic" },
  { slug: "kusina-ni-aling-rosa", name: "Kusina ni Aling Rosa", what: "A family restaurant" },
];

/** One sample at a time, large: the phone page on a phone, the wide one elsewhere. The names under it change it. */
function Samples() {
  const [{ at, last, turns }, setShown] = useState({ at: 0, last: -1, turns: 0 });
  // The first sample scrolls itself. One chosen by hand starts at the top of its page and stays there.
  const tours = (i: number) => turns === 0 || (turns === 1 && i === last);
  return (
    <div>
      {/* Each site comes out of the gateway, by daylight. */}
      <div className="gateway-day overflow-hidden rounded-2xl px-10 pt-24 sm:px-12 sm:pt-28 lg:rounded-[2rem] lg:pt-56">
        <div className="gw-walk relative mx-auto aspect-[3/4] max-w-5xl overflow-hidden rounded-t-2xl bg-white shadow-[0_0_5rem_-0.5rem_rgb(2_27_75/0.4)] [container-type:size] sm:aspect-[16/10] lg:rounded-t-xl">
          {SAMPLES.map((s, i) => (
            <div key={s.slug} aria-hidden={i !== at} className={cx("absolute inset-0", i === at ? "z-10" : i !== last && "invisible", i === at && last >= 0 && "gw-gate")}>
              {([["phone", 390, 1500, "80vw", "sm:hidden"], ["home", 1440, 1860, "(min-width: 1100px) 64rem, 92vw", "max-sm:hidden"]] as const).map(([cut, width, height, sizes, only]) => (
                <Image key={cut} src={`/examples/${s.slug}-${cut}.webp`} width={width} height={height} sizes={sizes}
                  alt={i === at ? `The homepage ${BRAND} made for ${s.name}, a sample listing` : ""} className={cx("h-auto w-full", tours(i) && "gw-tour", only)} />
              ))}
            </div>
          ))}
        </div>
      </div>
      <div role="group" aria-label="Choose a sample" className="mt-6 grid gap-x-4 sm:grid-cols-3 lg:mt-8 lg:gap-x-8">
        {SAMPLES.map((s, i) => (
          <button key={s.slug} type="button" aria-pressed={i === at} onClick={() => { if (i !== at) setShown({ at: i, last: at, turns: turns + 1 }); }}
            className={cx("min-h-16 cursor-pointer border-t-[3px] py-4 text-left transition-colors duration-200", i === at ? "border-glow text-ube-900" : "border-ube-100 text-stone-600 hover:border-ube-200 hover:text-ube-900")}>
            <span className="block font-display text-base lg:text-lg">{s.name}</span>
            <span className="mt-1 block">{s.what}</span>
          </button>
        ))}
      </div>
    </div>
  );
}

const ASKS = ["Are you open on Sunday?", "What do you repair?", "Can you fix my car by 5pm today?"];

/** The owner's switch and the visitor's chat in one pane: change the hours and the answer changes. */
function ChatPane({ helper }: { helper: boolean }) {
  const [sunday, setSunday] = useState(true);
  const [asked, setAsked] = useState(0);
  const [typing, setTyping] = useState(false); // a moment's thought, so the new answer is seen to be new
  const change = (what: () => void) => { what(); setTyping(!window.matchMedia("(prefers-reduced-motion: reduce)").matches); };
  useEffect(() => {
    if (!typing) return;
    const done = setTimeout(() => setTyping(false), 700);
    return () => clearTimeout(done);
  }, [typing, asked, sunday]);
  const answer = [
    sunday ? "Yes, we're open every day, Sunday too, from 8am to 6pm." : "We're closed on Sunday. We're open Monday to Saturday, 8am to 6pm.",
    "Cars and vans. We do oil changes, brakes, tires and engine repairs.",
    "I'm not sure about that. Leave your name and phone or email and we'll get back to you.",
  ][asked];
  return (
    <div className="flex h-full flex-col">
      <label className="flex min-h-12 cursor-pointer items-center justify-between gap-4">
        <span className="font-semibold">Open on Sunday <span className="block text-sm font-normal text-stone-700">You change this on your phone</span></span>
        <input type="checkbox" role="switch" checked={sunday} onChange={(e) => { const on = e.target.checked; change(() => setSunday(on)); }} className="peer sr-only" />
        <span aria-hidden="true" className={cx("flex h-8 w-14 shrink-0 items-center rounded-full p-1 transition-colors peer-focus-visible:outline-3 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-ube-700", sunday ? "bg-ube-700" : "bg-stone-400")}>
          <span className={cx("size-6 rounded-full bg-white transition-transform", sunday && "translate-x-6")} />
        </span>
      </label>
      <div role="log" aria-label="Sample chat" className="grid min-h-52 flex-1 content-center gap-3 py-6 text-lg leading-snug">
        <p key={`q${asked}`} className="gw-enter max-w-[85%] justify-self-end rounded-xl rounded-br-none bg-ube-100 px-4 py-3">{ASKS[asked]}</p>
        {typing
          ? <p aria-hidden="true" className="flex h-12 items-center gap-1.5 justify-self-start rounded-xl rounded-bl-none bg-ube-900 px-4">{[0, 1, 2].map((i) => <span key={i} style={nth(i)} className="gw-dot size-2 rounded-full bg-lamp-200" />)}</p>
          : <p key={`a${asked}${sunday}`} className="gw-enter max-w-[85%] justify-self-start rounded-xl rounded-bl-none bg-ube-900 px-4 py-3 text-white">{answer}</p>}
      </div>
      <div role="group" aria-label="Ask the assistant" className="flex flex-wrap gap-2">
        {ASKS.map((ask, i) => (
          <button key={ask} type="button" aria-pressed={i === asked} onClick={() => change(() => setAsked(i))}
            className={cx("gw-press min-h-11 cursor-pointer rounded-md px-3.5 py-1.5 text-left text-[0.9375rem] font-semibold", i === asked ? "bg-ube-900 text-white" : "bg-ube-50 text-ube-900 hover:bg-ube-100")}>{ask}</button>
        ))}
      </div>
      <p className="mt-3 text-sm text-stone-700">{helper ? "A sample chat. Try the switch, then ask again." : "A sample chat. You can turn the assistant on from your account once you've claimed your website."}</p>
    </div>
  );
}

function money(cents: number, currency: string) {
  return new Intl.NumberFormat("en-PH", { style: "currency", currency, maximumFractionDigits: 0 }).format(cents / 100);
}

export default function Home() {
  const helper = useFreeHelper(); // whether a claimed free site really gets the assistant: gates what we promise
  const [plans, setPlans] = useState<Plan[]>([]);
  const [plansFailed, setPlansFailed] = useState(false);
  const [address, setAddress] = useState("");
  const loadPlans = useCallback(() => {
    setPlansFailed(false);
    api<Plan[]>("/billing/plans", { auth: false, timeoutMs: 15_000 }).then(setPlans).catch(() => setPlansFailed(true));
  }, []);
  useEffect(loadPlans, [loadPlans]);

  return (
    <div id="top" className="gw-home min-h-dvh overflow-x-clip bg-paper text-ink selection:bg-lamp-200">
      <a href="#samples" className="sr-only z-30 rounded-md bg-white px-4 py-3 font-semibold text-ube-900 focus:not-sr-only focus:fixed focus:left-4 focus:top-4">Skip the menu</a>
      <SiteHeader />

      <main>
        {/* The gateway: agents going through it, and one thing to do. */}
        <section className="gateway relative isolate -mt-[4.5rem] flex min-h-[max(100svh,44rem)] flex-col overflow-hidden text-white lg:-mt-20">
          <Gateway />
          {/* The words need a calm, dark place to stand. */}
          <div aria-hidden="true" className="absolute inset-0 bg-[linear-gradient(180deg,rgb(4_20_60/0.62)_0_3.5rem,rgb(4_20_60/0.2)_8rem,rgb(4_20_60/0.56)_26svh,rgb(4_20_60/0.86)_42svh)] lg:bg-[linear-gradient(180deg,rgb(4_20_60/0.62)_0_3.75rem,transparent_11rem),linear-gradient(90deg,rgb(4_20_60/0.84)_0_28%,rgb(4_20_60/0.7)_51%,transparent_65%)]" />
          <div id="find" className="relative mx-auto flex w-full max-w-[90rem] flex-1 scroll-mt-20 flex-col justify-end px-5 pb-12 pt-[26svh] lg:justify-center lg:px-8 lg:pb-16 lg:pt-32">
            <h1 className={cx(h1, "gw-arrive max-w-[13ch]")}>
              We made a website for your business. Claim it free.
            </h1>
            <p style={nth(1)} className="gw-arrive mb-9 mt-7 max-w-[34rem] text-lg leading-relaxed text-ube-100 lg:mb-10 lg:mt-8 lg:text-xl lg:leading-relaxed">
              {helper ? "Get your business online for free, with a website that answers customer questions." : "Get your business online for free."}{" "}
              When you&apos;re ready, {BRAND} can also take bookings and follow up with customers for you.
            </p>
            <div style={nth(2)} className="gw-arrive"><FindForm onAddress={setAddress} /></div>
            <p className="mt-5 min-h-14 max-w-lg text-ube-100">{address
              ? <span className="font-semibold text-white [overflow-wrap:anywhere]">{address}.{SITE_DOMAIN}</span>
              : <>Got an email or a text from us? The address is in it. No message?{" "}
                <Link href="/get-started" className="whitespace-nowrap font-semibold text-white underline underline-offset-4">Get a Free Website</Link></>}</p>
          </div>
        </section>

        <section id="samples" className="mx-auto max-w-[90rem] px-5 py-20 lg:px-8 lg:py-32">
          <h2 className={cx(h2, "max-w-4xl text-ube-900")}>A website that looks like your business</h2>
          <p className={cx(lead, "mb-10 mt-5 text-stone-700 lg:mb-14 lg:mt-6")}>We look for businesses with no website and build each one a site from its own name, services and town. Then we tell the owner. These three are samples, not customers.</p>
          <Samples />
        </section>

        {/* The way in, step by step: each arch lets in more light, and the last is open. */}
        <section id="how-it-works" className="bg-night bg-[radial-gradient(60%_24rem_at_50%_100%,rgb(31_107_224/0.4),transparent)] py-20 text-white lg:py-32">
          <div className="mx-auto max-w-[90rem] px-5 lg:px-8">
            <h2 className={cx(h2, "max-w-4xl")}>Nothing goes live until you say so</h2>
            <p className={cx(lead, "mt-5 text-ube-100 lg:mt-6")}>If we found your business in a public listing with no website, we built one and sent you a private link. If you ask us for a website, we build it and email you the link.</p>
            <ol className="mt-12 grid gap-10 lg:mt-20 lg:grid-cols-4 lg:gap-x-8">
              {STOPS.map((s, i) => (
                <li key={s.key} className="grid grid-cols-[7.5rem_1fr] items-center gap-x-5 lg:block">
                  <StepScene step={s.key} lit={(i + 1) / STOPS.length} />
                  <div>
                    <h3 className="font-display text-lg lg:mt-7 lg:text-xl">{s.title}</h3>
                    <p className="mt-2 max-w-sm leading-relaxed text-ube-100 lg:text-lg lg:leading-relaxed">{s.key === "live" && helper ? LIVE_BODY_WITH_HELPER : s.body}</p>
                  </div>
                </li>
              ))}
            </ol>
          </div>
        </section>

        <section id="ai-for-business" className="border-t border-white/10 bg-night py-20 text-white lg:py-32">
          <div className="mx-auto max-w-[90rem] px-5 lg:px-8">
            <div className="grid gap-12 lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)] lg:items-center lg:gap-24">
              <div>
                <h2 className={cx(h2, "gw-lit lg:text-[clamp(1.9rem,2.6vw,2.75rem)] lg:leading-[1.2]")}>Let {BRAND} handle repetitive customer questions while you focus on your business.</h2>
                <p className={cx(lead, "mt-5 text-ube-100 lg:mt-6")}>{helper ? "The first two below come with your free website. Add the others only when you need them." : "Start with the free website. Add more only when you need it."}</p>
              </div>
              <div className="rounded-2xl bg-white p-5 text-ink sm:p-8"><ChatPane helper={helper} /></div>
            </div>
            <div className="mt-14 grid gap-12 lg:mt-24 lg:grid-cols-2 lg:gap-16">
              {problems(helper).map((group, g) => (
                <section key={g} aria-labelledby={`plan-${g}`}>
                  <h3 id={`plan-${g}`} className={cx("text-lg font-semibold", g === 0 ? "text-lamp-200" : "text-white")}>{group.plan}</h3>
                  <ul className="mt-4 divide-y divide-white/15 border-t border-white/15">
                    {group.items.map((p, i) => (
                      <li key={p.when} style={nth(i)} className="gw-rise grid grid-cols-[2.75rem_1fr] gap-x-4 py-5 lg:py-6">
                        <span className="grid size-11 place-items-center rounded-md bg-white/10 text-lamp-200"><Icon name={p.icon} className="size-5.5" /></span>
                        <div>
                          <h4 className="text-lg font-semibold leading-snug lg:text-xl">{p.when}</h4>
                          <p className="mt-1 leading-relaxed text-ube-100 lg:text-lg lg:leading-relaxed">{p.help}</p>
                        </div>
                      </li>
                    ))}
                  </ul>
                </section>
              ))}
            </div>
          </div>
        </section>

        <section id="plans" className="gateway-day gateway-day-wide py-20 lg:py-32">
          <div className="mx-auto max-w-[90rem] px-5 lg:px-8">
          <h2 className={cx(h2, "max-w-4xl text-ube-900")}>Free to start, and free to stay</h2>
          {plansFailed ? (
            <div role="alert" className="mt-8 flex flex-wrap items-center gap-4 text-lg">
              <span>We couldn&apos;t load our plans just now. Claiming your website is free.</span>
              <button type="button" onClick={loadPlans} className={action}>Try again</button>
            </div>
          ) : (
            <>
              <ul aria-busy={!plans.length} className="mt-10 grid gap-4 lg:mt-14 lg:auto-cols-fr lg:grid-flow-col lg:gap-6">
                {!plans.length && [0, 1, 2].map((i) => <li key={i} aria-hidden="true" className="min-h-72 rounded-2xl bg-white/70 motion-safe:animate-pulse" />)}
                {plans.map((p, i) => {
                  const free = p.price_monthly_cents === 0;
                  return (
                    <li key={p.code} style={nth(i * 1.5)} className={cx("gw-rise flex flex-col rounded-2xl p-6 lg:p-9", free ? "gateway gateway-floor gw-scrim text-white shadow-[0_0_4rem_-0.5rem_rgb(31_107_224/0.7)]" : "bg-white shadow-[0_1.5rem_3rem_-1.5rem_rgb(2_27_75/0.35)]")}>
                      <h3 className={cx("font-display text-lg font-semibold lg:text-xl", !free && "text-ube-900")}>{p.name}</h3>
                      <p className={cx("mt-4 font-display text-4xl font-semibold tabular-nums", !free && "text-ube-900")}>{money(p.price_monthly_cents, p.currency)}<span className={cx("ml-2 text-base font-normal tracking-normal", free ? "text-ube-100" : "text-stone-600")}>a month</span></p>
                      <p className={cx("mt-5 leading-relaxed lg:text-lg lg:leading-relaxed", free ? "text-ube-100" : "text-stone-700")}>{p.description}</p>
                      {free && <div className="mt-auto pt-8"><Link href="/get-started" className={cx(action, "w-full")}>Get a Free Website</Link></div>}
                    </li>
                  );
                })}
              </ul>
              <p className="mt-6 max-w-2xl leading-relaxed text-stone-700 lg:text-lg lg:leading-relaxed">Everyone starts on Free. Once you&apos;ve claimed your website, you can move to a paid plan from your account.</p>
            </>
          )}
          </div>
        </section>

        <section id="questions" className="bg-[linear-gradient(180deg,var(--color-paper),#d6e5f8)] py-20 lg:py-32">
          <div className="mx-auto grid max-w-[90rem] gap-10 px-5 lg:grid-cols-[minmax(0,0.8fr)_minmax(0,1.2fr)] lg:px-8">
            <h2 className={cx(h2, "self-start text-ube-900 lg:sticky lg:top-28")}>Got a message from us?</h2>
            <div className="grid gap-3">
              {questions(helper).map((item) => (
                <details key={item.q} className="group rounded-2xl border border-white bg-white/60 px-5 transition-[background-color,box-shadow] duration-300 hover:bg-white open:bg-white open:shadow-[0_1.5rem_3rem_-1.5rem_rgb(2_27_75/0.35)] lg:px-7">
                  <summary className="flex min-h-14 cursor-pointer list-none items-center justify-between gap-4 py-4 text-lg font-semibold hover:text-ube-500 [&::-webkit-details-marker]:hidden">
                    {item.q}
                    <svg viewBox="0 0 16 16" aria-hidden="true" className="size-9 shrink-0 rounded-full bg-ube-100 p-2 text-ube-900 transition duration-300 group-open:rotate-45 group-open:bg-glow group-open:text-white"><path d="M8 3v10M3 8h10" fill="none" stroke="currentColor" strokeWidth="1.750" strokeLinecap="round" /></svg>
                  </summary>
                  <p className="max-w-2xl pb-6 text-lg leading-relaxed text-stone-700">{item.a}</p>
                </details>
              ))}
            </div>
          </div>
        </section>

        {/* The gateway again, to close the page. */}
        <section className="gateway relative isolate overflow-hidden text-white">
          <Gateway />
          <div aria-hidden="true" className="absolute inset-0 bg-[linear-gradient(180deg,rgb(4_20_60/0.62)_0_60%,var(--color-night))] lg:bg-[linear-gradient(180deg,transparent_60%,var(--color-night)),linear-gradient(90deg,rgb(4_20_60/0.84)_0_30%,rgb(4_20_60/0.68)_57%,transparent_76%)]" />
          <div className="relative mx-auto max-w-[90rem] px-5 py-24 lg:px-8 lg:py-40">
            <h2 className={cx(h1, "max-w-[15ch] [overflow-wrap:anywhere]")}>Is {address.slice(0, 32) || "your business"} already on {BRAND}?</h2>
            <div className="mt-10 lg:mt-14"><FindForm onAddress={setAddress} /></div>
            <p className="mt-5 text-ube-100">Not yet? <Link href="/get-started" className="font-semibold text-white underline underline-offset-4">Get a free website</Link></p>
          </div>
        </section>
      </main>

      <footer className="bg-night text-ube-100">
        <div className="mx-auto grid max-w-[90rem] gap-10 px-5 py-14 md:grid-cols-[1.3fr_1fr_1.2fr] lg:px-8">
          <div>
            <BrandLogo on="dark" size="lg" />
            <p className="mt-4 font-display text-lg font-bold text-white">The Next Step for Every Business.</p>
            <p className="mt-2 max-w-xs leading-relaxed">Helping small businesses get online and grow through practical AI automation.</p>
          </div>
          <nav aria-labelledby="footer-owners">
            <h2 id="footer-owners" className="font-semibold text-white">For business owners</h2>
            <ul className="mt-2 grid">
              {[["#find", "Find My Website"], ["/get-started", "Get a Free Website"], ["#ai-for-business", "AI for Business"], ["#how-it-works", "How It Works"],
                ["#samples", "Examples"], ["#questions", "Questions and answers"], ["/login", "Sign in to manage your site"]].map(([href, label]) => (
                <li key={href}><a href={href} className="inline-flex min-h-11 items-center underline-offset-4 hover:text-white hover:underline">{label}</a></li>
              ))}
            </ul>
          </nav>
          <div>
            <h2 className="font-semibold text-white">Not interested?</h2>
            <p className="mt-3 leading-relaxed">You don&apos;t need to do anything. To stop our messages, use the unsubscribe link at the bottom of any email we sent you, or reply STOP to a text.</p>
            <p className="mt-8 flex flex-wrap gap-x-6">
              {[["/privacy", "Privacy"], ["/terms", "Terms"], ["#top", "Back to top"]].map(([href, label]) => (
                <a key={href} href={href} className="inline-flex min-h-11 items-center underline-offset-4 hover:text-white hover:underline">{label}</a>
              ))}
            </p>
            <p>© {new Date().getFullYear()} {BRAND}, part of Guma One</p>
          </div>
        </div>
      </footer>
      <GumaChat />
    </div>
  );
}

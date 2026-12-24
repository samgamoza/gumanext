"use client";

import Image from "next/image";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useId, useState } from "react";
import { BrandLogo } from "@/components/logo";
import { SlidingWindow, StillWindow } from "@/components/capiz-window";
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
  { key: "shown", title: "Shown to you", body: "You get a private link by text or email. Only someone with that link can see the site." },
  { key: "claimed", title: "Claimed", body: "You check the details, fix anything that's wrong, and confirm it's you with a code sent to your phone or email." },
  { key: "live", title: "Live", body: LIVE_BODY },
] as const;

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
  return value.trim().toLowerCase().replace(/^https?:\/\//, "").replace(SITE_SUFFIX, "").replace(/\/.*$/, "")
    // From here on, the way the server names a site (backend: normalization.slugify), so a business name finds it too.
    .normalize("NFKD").replace(/[^ -~]/g, "").replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 63).replace(/-+$/, "");
}

const action = "gw-press inline-flex min-h-13 items-center justify-center rounded-md bg-ube-700 px-6 text-base font-semibold text-white hover:bg-ube-800";
const h2 = "font-display text-4xl font-semibold leading-[1.08] sm:text-5xl lg:text-[3.5rem]";

/** The real primary action: look up a site by its address on the site domain. */
function FindForm({ onAddress }: { onAddress?: (slug: string) => void }) {
  const router = useRouter();
  const id = useId();
  const [value, setValue] = useState("");
  const [hint, setHint] = useState("");
  return (
    <form className="w-full max-w-lg text-ink" onSubmit={(e) => {
      e.preventDefault();
      const slug = toSlug(value);
      if (!slug) { setHint("Type your business name as it appears in the address we sent you."); return; }
      router.push(`/claim/${encodeURIComponent(slug)}`);
    }}>
      <label htmlFor={id} className="mb-2 block font-semibold">Your website address</label>
      <div className="flex h-14 items-center rounded-md border-2 border-ube-900 bg-white px-4 focus-within:outline-3 focus-within:outline-offset-2 focus-within:outline-ube-500">
        <input id={id} value={value} placeholder="your-business" autoCapitalize="none" autoCorrect="off" spellCheck={false}
          onChange={(e) => { setValue(e.target.value); onAddress?.(toSlug(e.target.value)); setHint(""); }}
          aria-describedby={hint ? `${id}-hint` : undefined}
          className="h-full min-w-0 flex-1 bg-transparent text-lg placeholder:text-stone-500 focus:outline-none" />
        <span className="shrink-0 text-stone-600">.{SITE_DOMAIN}</span>
      </div>
      {hint && <p id={`${id}-hint`} role="alert" className="mt-2 font-semibold text-red-700">{hint}</p>}
      <button type="submit" className={cx(action, "mt-3 w-full sm:w-auto")}>Find My Website</button>
    </form>
  );
}

const SAMPLES = [
  { slug: "kusina-ni-aling-rosa", name: "Kusina ni Aling Rosa", what: "A carinderia in San Fernando, Pampanga" },
  { slug: "dela-cruz-auto-repair", name: "Dela Cruz Auto Repair", what: "A repair shop" },
  { slug: "sunrise-dental-care", name: "Sunrise Dental Care", what: "A dental clinic" },
];

/** A row of three windows. Opening one slides the others shut. */
function Samples() {
  const [at, setAt] = useState(0);
  return (
    <div className="flex h-[34rem] gap-2 rounded-xl bg-ube-900 p-2 max-md:h-[40rem] max-md:flex-col lg:h-[38rem]">
      {SAMPLES.map((s, i) => {
        const on = i === at;
        return (
          <button key={s.slug} type="button" aria-expanded={on} onClick={() => setAt(i)} style={{ flexGrow: on ? 9 : 1 }}
            className="pane-grow group relative min-h-0 min-w-0 basis-0 overflow-hidden rounded-[3px] text-left focus-visible:outline-lamp-200">
            <Image src={`/examples/${s.slug}-desktop.png`} width={1440} height={900} sizes="(min-width: 1024px) 60rem, 100vw"
              alt={on ? `The homepage ${BRAND} made for ${s.name}, a sample listing` : ""} className="absolute inset-0 size-full object-cover object-top" />
            <span className={cx("capiz absolute inset-0 transition-opacity duration-500", on && "opacity-0")} />
            <span className={cx("absolute rounded-md font-semibold", on ? "bottom-4 left-4 bg-ube-900 px-4 py-3 text-white" : "bg-white text-ube-900 left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 px-3 py-4 md:py-5 md:[writing-mode:vertical-rl]")}>
              <span className="block whitespace-nowrap">{s.name}</span>{on && <span className="block text-sm font-normal text-ube-100">{s.what}</span>}
            </span>
          </button>
        );
      })}
    </div>
  );
}

const ASKS = ["Are you open on Sunday?", "What do you serve?", "Can I order 20 packed lunches for tomorrow?"];

/** The owner's switch and the visitor's chat in one pane: change the hours and the answer changes. */
function ChatPane({ helper }: { helper: boolean }) {
  const [sunday, setSunday] = useState(true);
  const [asked, setAsked] = useState(0);
  const answer = [
    sunday ? "Yes, we're open every day, Sunday too, from 6am to 8pm." : "We're closed on Sunday. We're open Monday to Saturday, 6am to 8pm.",
    "Home-cooked food for dine-in and takeout, and we cater too.",
    "I'm not sure about that. Leave your name and phone or email and we'll get back to you.",
  ][asked];
  return (
    <div className="flex h-full flex-col">
      <label className="flex min-h-12 cursor-pointer items-center justify-between gap-4">
        <span className="font-semibold">Open on Sunday <span className="block text-sm font-normal text-stone-700">You change this on your phone</span></span>
        <input type="checkbox" role="switch" checked={sunday} onChange={(e) => setSunday(e.target.checked)} className="peer sr-only" />
        <span aria-hidden="true" className={cx("flex h-8 w-14 shrink-0 items-center rounded-full p-1 transition-colors peer-focus-visible:outline-3 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-ube-700", sunday ? "bg-ube-700" : "bg-stone-400")}>
          <span className={cx("size-6 rounded-full bg-white transition-transform", sunday && "translate-x-6")} />
        </span>
      </label>
      <div role="log" aria-label="Sample chat" className="grid min-h-52 flex-1 content-center gap-3 py-6 text-lg leading-snug">
        <p key={`q${asked}`} className="gw-enter max-w-[85%] justify-self-end rounded-xl rounded-br-none bg-white px-4 py-3">{ASKS[asked]}</p>
        <p key={`a${asked}${sunday}`} className="gw-enter max-w-[85%] justify-self-start rounded-xl rounded-bl-none bg-ube-900 px-4 py-3 text-white">{answer}</p>
      </div>
      <div role="group" aria-label="Ask the assistant" className="flex flex-wrap gap-2">
        {ASKS.map((ask, i) => (
          <button key={ask} type="button" aria-pressed={i === asked} onClick={() => setAsked(i)}
            className={cx("gw-press min-h-11 rounded-md px-3.5 py-1.5 text-left text-[0.9375rem] font-semibold", i === asked ? "bg-ube-900 text-white" : "bg-white/70 hover:bg-white")}>{ask}</button>
        ))}
      </div>
      <p className="mt-3 text-sm text-stone-700">{helper ? "A sample chat. Try the switch, then ask again." : "A sample chat. You can turn the assistant on from your account once you've claimed your website."}</p>
    </div>
  );
}

function money(cents: number, currency: string) {
  return cents === 0 ? "Free" : new Intl.NumberFormat("en-PH", { style: "currency", currency, maximumFractionDigits: 0 }).format(cents / 100);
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
      <header className="mx-auto flex max-w-[90rem] items-center justify-between gap-3 px-5 py-2.5 lg:px-8 lg:py-4">
        <BrandLogo />
        <nav aria-label="Main" className="flex items-center font-medium">
          {[["#samples", "Examples"], ["#how-it-works", "How It Works"], ["#ai-for-business", "AI for Business"], ["#plans", "Plans"], ["#questions", "Questions"]].map(([href, label]) => (
            <a key={href} href={href} className="hidden min-h-11 items-center rounded-md px-4 hover:bg-white lg:inline-flex">{label}</a>
          ))}
          <Link href="/login" className="inline-flex min-h-11 items-center rounded-md px-4 font-semibold text-ube-700 hover:bg-white">Sign In</Link>
        </nav>
      </header>

      <main>
        {/* The whole opening is one window: the words on its fixed side, the owner's website behind the side that slides. */}
        <section className="mx-auto max-w-[90rem] px-3 lg:px-8">
          <div className="grid grid-cols-1 gap-2.5 rounded-xl bg-ube-900 p-2.5 lg:min-h-[min(46rem,calc(100svh-7rem))] lg:grid-cols-[minmax(0,1fr)_minmax(0,1.12fr)]">
            <div id="find" className="flex scroll-mt-4 flex-col justify-center rounded-[3px] bg-white px-5 py-10 sm:px-10 lg:px-14">
              <h1 className="font-display text-[clamp(2.25rem,9.6vw,3.25rem)] font-semibold leading-[1.04] text-ube-900 lg:text-[clamp(2.75rem,4.1vw,4rem)]">
                Your business website is already built. Claim it free.
              </h1>
              <p className="mb-8 mt-5 max-w-lg text-lg leading-relaxed text-stone-700">
                {helper ? "Get your business online for free with a website that answers customer questions." : "Get your business online for free."}{" "}
                When you&apos;re ready, {BRAND} can help with bookings, follow-ups, and everyday tasks using AI.
              </p>
              <FindForm onAddress={setAddress} />
              <p className="mt-5 max-w-lg text-stone-700">Got a text or an email from us? The address is in it. No message?{" "}
                <Link href="/get-started" className="font-semibold text-ube-700 underline underline-offset-4">Get a Free Website</Link></p>
            </div>
            <div className="flex min-h-[26rem] flex-col gap-2.5">
              <p className="truncate rounded-[3px] bg-lamp-100 px-5 py-2.5 font-semibold text-ube-900" aria-live="off">{address || "your-business"}.{SITE_DOMAIN}</p>
              <SlidingWindow label="Slide the window open" className="flex-1 rounded-[3px]">
                <Image src="/examples/kusina-ni-aling-rosa-desktop.png" width={1440} height={900} priority sizes="(min-width: 1024px) 50rem, 100vw"
                  alt={`Behind the window: the homepage ${BRAND} made for Kusina ni Aling Rosa, a sample listing`} className="absolute inset-0 size-full object-cover object-[22%_0]" />
              </SlidingWindow>
            </div>
          </div>
          <p className="px-2 pt-3 text-stone-600">Slide the window. Behind it is a real website we made from a sample listing.</p>
        </section>

        <section id="samples" className="mx-auto max-w-[90rem] scroll-mt-8 px-5 py-20 lg:px-8 lg:py-32">
          <div className="mb-10 grid gap-4 lg:grid-cols-2 lg:items-end">
            <h2 className={cx(h2, "text-ube-900")}>What a site looks like</h2>
            <p className="max-w-xl text-lg leading-relaxed text-stone-700">We look for businesses with no website, build each one a site from its own name, services and town, and tell the owner. We&apos;re starting in the Philippines. These three are samples.</p>
          </div>
          <Samples />
        </section>

        <section id="how-it-works" className="scroll-mt-8 bg-white py-20 lg:py-32">
          <div className="mx-auto max-w-[90rem] px-5 lg:px-8">
            <h2 className={cx(h2, "max-w-3xl text-ube-900")}>It opens only when you say so</h2>
            <p className="mt-5 max-w-2xl text-lg leading-relaxed text-stone-700">There are two ways in. We found your business in a public listing with no website, so we built one and sent you a private link. Or you ask us, and we email you the link.</p>
            <ol className="mt-14 grid gap-x-6 gap-y-12 sm:grid-cols-2 lg:grid-cols-4">
              {STOPS.map((s, i) => (
                <li key={s.key}>
                  <StillWindow open={[0, 22, 60, 101][i]} className="aspect-[4/3]">
                    <Image src="/examples/sunrise-dental-care-desktop.png" alt="" width={1440} height={900} sizes="20rem" className="absolute inset-0 size-full object-cover object-top" />
                  </StillWindow>
                  <h3 className="mt-5 font-display text-2xl font-semibold text-ube-900">{s.title}</h3>
                  <p className="mt-2 leading-relaxed text-stone-700">{s.key === "live" && helper ? LIVE_BODY_WITH_HELPER : s.body}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        {/* Night: a lit pane is what the free website already does. The others are there when they're wanted. */}
        <section id="ai-for-business" className="capiz-night scroll-mt-8 px-3 py-16 text-white lg:px-8 lg:py-28">
          <div className="mx-auto grid max-w-[82rem] grid-cols-1 gap-2.5 rounded-xl bg-ube-950 p-2.5 lg:grid-cols-4">
            <div className="rounded-[3px] bg-ube-900 p-6 sm:p-10 lg:col-span-2">
              <h2 className="font-display text-3xl font-semibold leading-[1.12] sm:text-[2.75rem]">Let {BRAND} handle repetitive customer questions while you focus on your business.</h2>
              <p className="mt-5 text-lg leading-relaxed text-ube-100">{helper ? "The lit windows come with your free website. Add the others only when you need them." : "Start with the free website. Add more only when you need it."}</p>
            </div>
            <div className="rounded-[3px] bg-lamp-100 p-5 text-ink sm:p-7 lg:col-span-2 lg:row-span-2"><ChatPane helper={helper} /></div>
            {problems(helper).map((p, i) => (
              <article key={p.when} className={cx("flex flex-col rounded-[3px] p-6 text-ink", i < 2 ? "bg-lamp-100" : "bg-white", i > 2 && "lg:col-span-1", i === 2 && "lg:col-span-2")}>
                <h3 className="font-display text-xl font-semibold leading-snug">{p.when}</h3>
                <p className="mb-5 mt-2 leading-relaxed text-stone-700">{p.help}</p>
                <p className={cx("mt-auto font-semibold", i < 2 ? "text-lamp-700" : "text-ube-700")}>{i < 2 ? p.plan : `${p.plan} plan`}</p>
              </article>
            ))}
          </div>
        </section>

        <section id="plans" className="mx-auto max-w-[90rem] scroll-mt-8 px-5 py-20 lg:px-8 lg:py-32">
          <h2 className={cx(h2, "text-ube-900")}>Free to start, and free to stay</h2>
          {plansFailed ? (
            <div role="alert" className="mt-8 flex flex-wrap items-center gap-4 text-lg">
              <span>We couldn&apos;t load our plans just now. Claiming your website is free.</span>
              <button type="button" onClick={loadPlans} className={action}>Try again</button>
            </div>
          ) : (
            <ul className="mt-10 divide-y divide-ube-200 border-y border-ube-200">
              {plans.map((p) => (
                <li key={p.code} className="grid gap-x-10 gap-y-2 py-8 md:grid-cols-[14rem_16rem_minmax(0,1fr)] md:items-baseline">
                  <h3 className="font-display text-2xl font-semibold text-ube-900">{p.name}</h3>
                  <p className="font-display text-4xl font-semibold tabular-nums text-ube-700">{money(p.price_monthly_cents, p.currency)}{p.price_monthly_cents > 0 && <span className="ml-2 text-base font-normal tracking-normal text-stone-600">a month</span>}</p>
                  <p className="max-w-xl text-lg leading-relaxed text-stone-700">{p.description}</p>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section id="questions" className="scroll-mt-8 bg-white py-20 lg:py-32">
          <div className="mx-auto grid max-w-[90rem] gap-10 px-5 lg:grid-cols-[minmax(0,0.8fr)_minmax(0,1.2fr)] lg:px-8">
            <h2 className={cx(h2, "text-ube-900")}>Got a message from us?</h2>
            <div className="divide-y divide-line border-y border-line">
              {questions(helper).map((item) => (
                <details key={item.q} className="group">
                  <summary className="flex min-h-14 cursor-pointer list-none items-center justify-between gap-4 py-4 text-lg font-semibold sm:text-xl [&::-webkit-details-marker]:hidden">
                    {item.q}
                    <svg viewBox="0 0 16 16" aria-hidden="true" className="size-5 shrink-0 text-ube-700 transition-transform duration-300 group-open:rotate-45"><path d="M8 3v10M3 8h10" fill="none" stroke="currentColor" strokeWidth="1.750" strokeLinecap="round" /></svg>
                  </summary>
                  <p className="max-w-2xl pb-6 text-lg leading-relaxed text-stone-700">{item.a}</p>
                </details>
              ))}
            </div>
          </div>
        </section>

        <section className="capiz px-3 py-16 lg:px-8 lg:py-28">
          <div className="mx-auto grid max-w-5xl grid-cols-1 gap-8 rounded-xl border-[10px] border-ube-900 bg-white p-6 sm:p-10 lg:grid-cols-2 lg:items-center lg:gap-14 lg:p-14">
            <h2 className="font-display text-3xl font-semibold leading-tight text-ube-900 [overflow-wrap:anywhere] sm:text-[2.75rem]">Is {address.slice(0, 32) || "your business"} already on {BRAND}?</h2>
            <div><FindForm onAddress={setAddress} /><p className="mt-4">Not yet? <Link href="/get-started" className="font-semibold text-ube-700 underline underline-offset-4">Get a free website</Link></p></div>
          </div>
        </section>
      </main>

      <footer className="bg-ube-950 text-ube-100">
        <div className="mx-auto grid max-w-[90rem] gap-10 px-5 py-14 md:grid-cols-[1.3fr_1fr_1.2fr] lg:px-8">
          <div>
            <BrandLogo on="dark" size="lg" />
            <p className="mt-4 font-display text-xl font-bold text-white">The Next Step for Every Business.</p>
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
            <p className="mt-3 leading-relaxed">You don&apos;t need to do anything. To stop our messages, reply STOP to a text, or use the unsubscribe link at the bottom of any email we sent you.</p>
            <p className="mt-8 flex flex-wrap gap-x-6">
              {[["/privacy", "Privacy"], ["/terms", "Terms"], ["#top", "Back to top"]].map(([href, label]) => (
                <a key={href} href={href} className="inline-flex min-h-11 items-center underline-offset-4 hover:text-white hover:underline">{label}</a>
              ))}
            </p>
            <p>© {new Date().getFullYear()} {BRAND}, part of Guma One</p>
          </div>
        </div>
      </footer>
    </div>
  );
}

"use client";

import Image from "next/image";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useId, useRef, useState } from "react";
import { display } from "@/components/landing-font";
import { LandingGlobe } from "@/components/landing-globe";
import { BrandLogo } from "@/components/logo";
import { cx } from "@/components/ui";
import { api, money } from "@/lib/api";
import { useFreeHelper } from "@/lib/free-helper";
import type { Plan } from "@/lib/types";
import { BRAND, SITE_DOMAIN } from "@/lib/brand";

// The sites shown here are real output of the site generator for the sample listings in database/seeds.
// They're labelled as samples on the page; never present them as customers.
const SAMPLES = [
  { slug: "kusina-ni-aling-rosa", phone: true, name: "Kusina ni Aling Rosa", trade: "Carinderia", place: "San Fernando, Pampanga", board: "bg-[#3a2014] text-[#fbe7cf]" },
  { slug: "dela-cruz-auto-repair", phone: false, name: "Dela Cruz Auto Repair", trade: "Auto repair shop", place: "Angeles City, Pampanga", board: "bg-[#b91c1c] text-white" },
  { slug: "sunrise-dental-care", phone: true, name: "Sunrise Dental Care", trade: "Dental clinic", place: "Malolos, Bulacan", board: "bg-[#115e59] text-[#e6f6f3]" },
];

const TRADES = ["Carinderias", "Auto repair shops", "Dental clinics", "Salons", "Barbershops", "Hardware stores",
  "Bakeries", "Laundry shops", "Vulcanizing shops", "Print shops", "Pharmacies", "Resorts", "Tailors", "Veterinary clinics"];

// What is said about the AI assistant depends on whether a claimed free site really gets it (see useFreeHelper).
const LIVE_BODY = "The moment you claim it, your site is online at its own address. Claiming is free.";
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
    ? "Yes. Claiming your website is free, and so is keeping it. It comes with an AI assistant that answers your visitors, up to a monthly allowance of conversations. More AI help, your own domain and bookings are optional paid plans that you can choose later, or never."
    : "Claiming your website is free. Your own domain, bookings and an AI assistant with no monthly limit are optional paid plans that you can choose later, or never." },
  { q: "What does the AI assistant do?", a: helper
    ? "It answers visitors' questions on your website, day and night, using only the details you confirmed and any answers you add. When it doesn't know, it says so and asks for a phone number or email, which it passes on to you. It tells visitors it is an automated assistant, and you can switch it off at any time."
    : "It answers visitors' questions on your website using only the details you confirmed and any answers you add. When it doesn't know, it says so and asks for a phone number or email, which it passes on to you. You can turn it on from your account once you've claimed your website." },
  { q: "Who can see it before I claim it?", a: "If we sent you a private link, only people with that link can see your preview. It goes online only when you claim it." },
  { q: "The details are wrong. Can I change them?", a: "Yes. You can correct your name, services, hours and contact details before you claim, and edit anything afterwards from your phone." },
  { q: "What if I'm not interested?", a: "You don't need to do anything. To stop our messages, reply STOP to a text, or use the unsubscribe link at the bottom of any email we sent you." },
  ];
}

const SITE_SUFFIX = new RegExp(`\\.${SITE_DOMAIN.replace(/\./g, "\\.")}.*$`);

function toSlug(value: string) {
  return value.trim().toLowerCase().replace(/^https?:\/\//, "").replace(SITE_SUFFIX, "").replace(/\/.*$/, "");
}

const mangoButton = "inline-flex h-14 shrink-0 items-center justify-center rounded-xl bg-mango-400 px-6 text-base font-semibold text-night-950 gw-press hover:bg-mango-300";

/** The real primary action: look up a site by its address on the site domain. */
function FindForm() {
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
            onChange={(e) => { setValue(e.target.value); setHint(""); }}
            placeholder="your-business"
            autoCapitalize="none"
            autoCorrect="off"
            spellCheck={false}
            aria-describedby={hint ? `${id}-hint` : undefined}
            className="h-full min-w-0 flex-1 bg-transparent text-base text-night-950 caret-night-700 placeholder:text-night-500 focus:outline-none"
          />
          <span className="shrink-0 text-base text-night-600">.{SITE_DOMAIN}</span>
        </div>
        <button type="submit" className={mangoButton}>Find my website</button>
      </div>
      {hint && <p id={`${id}-hint`} role="alert" className="mt-2 text-sm text-mango-300">{hint}</p>}
    </form>
  );
}

/** The hero's centrepiece: the text an owner receives, and the site its link opens. Both screenshots are real.
 *  On phones the phone leads and the browser frame sits behind it; from `lg` the browser leads. */
function HeroScene() {
  const helper = useFreeHelper();
  const scene = useRef<HTMLElement>(null);
  useEffect(() => {
    const node = scene.current;
    if (!node || !("IntersectionObserver" in window)) return;
    const observer = new IntersectionObserver(([entry]) => node.classList.toggle("gw-paused", !entry.isIntersecting));
    observer.observe(node);
    return () => observer.disconnect();
  }, []);

  return (
    <figure ref={scene} className="relative isolate mx-auto w-full max-w-xl lg:max-w-none">
      <div aria-hidden="true" className="absolute -inset-x-10 -inset-y-14 -z-10 rounded-[3rem] bg-[radial-gradient(60%_60%_at_70%_35%,rgb(116_64_230/0.55),transparent_70%),radial-gradient(45%_45%_at_25%_80%,rgb(240_120_90/0.35),transparent_70%)] blur-2xl" />
      <div className="ml-[30%] mt-[16%] overflow-hidden rounded-xl bg-white shadow-[0_30px_60px_-24px_rgb(0_0_0/0.8)] ring-1 ring-white/10 lg:ml-0 lg:mr-[15%] lg:mt-0">
        <div className="flex items-center gap-3 border-b border-night-950/10 bg-dawn-50 px-3 py-2">
          <span className="flex gap-1.5" aria-hidden="true">
            <span className="size-2.5 rounded-full bg-night-950/15" />
            <span className="size-2.5 rounded-full bg-night-950/15" />
            <span className="size-2.5 rounded-full bg-night-950/15" />
          </span>
          <span className="min-w-0 flex-1 truncate rounded-md bg-white px-2.5 py-1 text-xs text-night-700 ring-1 ring-night-950/10">kusina-ni-aling-rosa.{SITE_DOMAIN}</span>
        </div>
        <Image src="/examples/kusina-ni-aling-rosa-desktop.png" width={1920} height={1200} priority sizes="(min-width: 1024px) 36rem, 70vw"
          alt={`The homepage ${BRAND} generated for Kusina ni Aling Rosa, a sample carinderia listing in San Fernando, Pampanga`} className="block h-auto w-full" />
      </div>

      {/* The phone: a message thread, and the link's preview opening to fill the screen. */}
      <div className="absolute left-0 top-0 w-[56%] max-w-[15rem] rounded-[2rem] border-[6px] border-night-950 bg-night-950 shadow-[0_24px_48px_-16px_rgb(0_0_0/0.85)] ring-1 ring-white/15 lg:left-auto lg:right-0 lg:top-[24%] lg:w-[33%] lg:max-w-[13rem]">
        <div className="relative aspect-[390/844] overflow-hidden rounded-[1.5rem] bg-[#ece7f3]">
          <div className="flex items-center justify-center border-b border-night-950/10 bg-white/80 py-[7%] text-xs font-semibold text-night-800">{BRAND}</div>
          <div className="gw-bubble mx-[6%] mt-[8%] rounded-2xl rounded-bl-sm bg-white px-[7%] py-[6%] text-[0.8125rem] leading-snug text-night-900 shadow-sm lg:text-[0.6875rem]">
            Hi Kusina ni Aling Rosa! We made {sitePitch(helper)}. See it and claim it:
          </div>
          <Image src="/examples/kusina-ni-aling-rosa-phone.png" width={780} height={1688} sizes="15rem" alt="" className="gw-site absolute inset-0 size-full object-cover object-top" />
          <span className="gw-tap absolute left-1/2 top-[61%] -ml-4 size-8 rounded-full border-2 border-mango-400" />
        </div>
      </div>
      <figcaption className="ml-[60%] mt-4 text-xs leading-relaxed text-dawn-300 lg:ml-0 lg:max-w-[58%]">
        The text we send, and the site it opens. Real output, made for a sample listing.
      </figcaption>
    </figure>
  );
}

/** What each stop of the route produces, drawn as the thing itself. All of it is sample content. */
function StopArtifact({ stop }: { stop: (typeof STOPS)[number]["key"] }) {
  const helper = useFreeHelper();
  if (stop === "built") {
    return (
      <ul className="flex flex-wrap gap-2 text-sm" aria-label="What goes into a site">
        {["Kusina ni Aling Rosa", "Carinderia", "San Fernando, Pampanga", "Mobile number", "Open 6am to 8pm", "Lutong bahay"].map((chip) => (
          <li key={chip} className="rounded-full bg-night-700 px-3 py-1.5 text-dawn-50 ring-1 ring-white/10">{chip}</li>
        ))}
      </ul>
    );
  }
  if (stop === "shown") {
    return (
      <div className="max-w-sm rounded-2xl rounded-bl-md bg-dawn-50 px-4 py-3 text-sm leading-relaxed text-night-900">
        Hi Kusina ni Aling Rosa! We made {sitePitch(helper)}. See it and claim it:{" "}
        <span className="font-medium text-night-600 underline">{SITE_DOMAIN}/start/…</span> Reply STOP to opt out.
      </div>
    );
  }
  if (stop === "claimed") {
    return (
      <div>
        <div className="text-sm text-dawn-300">Your code</div>
        <div className="mt-2 flex gap-2 font-mono text-xl tabular-nums" aria-label="Sample six-digit code">
          {"482913".split("").map((digit, i) => (
            <span key={i} className="grid h-12 w-10 place-items-center rounded-lg bg-night-700 text-dawn-50 ring-1 ring-white/10">{digit}</span>
          ))}
        </div>
      </div>
    );
  }
  return (
    <div className="flex max-w-sm items-center gap-3 rounded-xl bg-dawn-50 px-4 py-3 text-sm text-night-900">
      <span className="size-2.5 shrink-0 rounded-full bg-emerald-500" aria-hidden="true" />
      <span className="min-w-0 truncate font-medium">your-business.{SITE_DOMAIN}</span>
      <span className="ml-auto shrink-0 rounded-full bg-emerald-100 px-2 py-0.5 text-xs font-medium text-emerald-800">Online</span>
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
    setInstant(true); // a key press is answered at once, with no animation
    setActive(next);
    setAuto(false);
    document.getElementById(`route-tab-${STOPS[next].key}`)?.focus();
  };

  return (
    <div ref={ref} className="rounded-3xl bg-night-800 p-5 ring-1 ring-white/10 sm:p-8 lg:p-10">
      <div role="tablist" aria-label="From built to live" className="relative grid grid-cols-4 gap-1.5 sm:gap-3">
        <span aria-hidden="true" className="absolute left-[12.5%] right-[12.5%] top-1/2 -mt-px h-0.5 rounded bg-night-600" />
        <span aria-hidden="true" style={{ transform: `scaleX(${active / (STOPS.length - 1)})` }}
          className={cx("absolute left-[12.5%] right-[12.5%] top-1/2 -mt-px h-0.5 origin-left rounded bg-mango-400 transition-transform ease-(--ease-out-expo)", instant ? "duration-0" : "duration-[400ms]")} />
        {STOPS.map((s, i) => (
          <button key={s.key} role="tab" type="button" aria-selected={i === active} aria-controls={`route-panel-${s.key}`} id={`route-tab-${s.key}`}
            tabIndex={i === active ? 0 : -1}
            onClick={() => { setInstant(false); setActive(i); setAuto(false); }}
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
      <div className="mt-8 grid border-t border-white/10 pt-8">
        {STOPS.map((s, i) => (
          <div key={s.key} id={`route-panel-${s.key}`} role="tabpanel" aria-labelledby={`route-tab-${s.key}`} aria-hidden={i !== active}
            className={cx("col-start-1 row-start-1 grid gap-6 transition-[opacity,filter] ease-(--ease-out-expo) lg:grid-cols-2 lg:items-center lg:gap-12", instant ? "duration-0" : "duration-200",
              i === active ? "opacity-100" : "pointer-events-none invisible opacity-0 blur-sm")}>
            <p className="max-w-md text-lg leading-relaxed text-dawn-200">{s.key === "live" && helper ? LIVE_BODY_WITH_HELPER : s.body}</p>
            <StopArtifact stop={s.key} />
          </div>
        ))}
      </div>
    </div>
  );
}

/** A working stand-in for the portal's editor: type in it and the preview changes. Nothing is saved. */
function EditDemo() {
  const [heading, setHeading] = useState("Lutong bahay, araw-araw");
  return (
    <div className="rounded-2xl bg-night-900 p-5 ring-1 ring-white/10">
      <label htmlFor="edit-demo" className="text-sm font-medium text-dawn-300">Headline on your homepage</label>
      <input id="edit-demo" value={heading} maxLength={48} onChange={(e) => setHeading(e.target.value)}
        className="mt-2 h-12 w-full rounded-lg bg-night-950 px-3.5 text-base text-dawn-50 ring-1 ring-white/15 focus:outline-none focus:ring-2 focus:ring-mango-400" />
      <div className="mt-4 overflow-hidden rounded-xl bg-[#3a2014] px-5 pb-7 pt-3.5 text-[#fbe7cf]">
        <div className="flex items-center justify-between border-b border-[#fbe7cf]/20 pb-2.5 text-sm">
          <span className="font-semibold">Kusina ni Aling Rosa</span>
          <span className="rounded-md bg-[#b8501a] px-2.5 py-1 text-xs font-semibold text-white">Call</span>
        </div>
        <div className="mt-4 min-h-[2.2em] font-display text-2xl font-bold leading-tight tracking-[-0.01em]">
          {heading || "Your headline"}<span aria-hidden="true" className="gw-caret ml-0.5 inline-block h-[0.9em] w-0.5 translate-y-0.5 bg-mango-400" />
        </div>
      </div>
      <p className="mt-3 text-xs text-dawn-400">Try it: type a new headline. This is a sample and nothing is saved.</p>
    </div>
  );
}

/** What an owner's inbox looks like once customers start writing. Sample messages. */
function InboxDemo({ helper }: { helper: boolean }) {
  // With the assistant on, a question the site can answer from the owner's details is answered; an order waits for them.
  const messages = [
    { from: "Maria", text: "Open po ba kayo sa Linggo?", when: "2 min ago", fresh: true, status: "Answered by your assistant" },
    { from: "Jun", text: "Pwede mag-order ng 20 packed lunch para bukas?", when: "1 hr ago", fresh: true, status: "Waiting for you" },
    { from: "Liza", text: "Salamat, ang sarap ng kare-kare!", when: "Yesterday", fresh: false, status: null },
  ];
  return (
    <div className="rounded-2xl bg-night-900 p-2 ring-1 ring-white/10">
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
              {helper && m.status && (
                <span className={cx("mt-1.5 inline-block rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-white/10",
                  m.status === "Waiting for you" ? "bg-mango-400/15 text-mango-300" : "bg-night-700 text-dawn-200")}>{m.status}</span>
              )}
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

  const loadPlans = useCallback(() => {
    setPlansFailed(false);
    api<Plan[]>("/billing/plans", { auth: false, timeoutMs: 15_000 }).then(setPlans).catch(() => setPlansFailed(true));
  }, []);
  useEffect(loadPlans, [loadPlans]);

  return (
    <div id="top" className={cx(display.variable, "gw-landing min-h-dvh overflow-x-clip bg-night-900 text-dawn-50 selection:bg-mango-400 selection:text-night-950")}>
      <header className="sticky top-3 z-30 mx-auto max-w-6xl px-3 sm:px-5">
        <div className="gw-on-light flex items-center justify-between gap-2 rounded-2xl bg-dawn-50 py-2 pl-3 pr-2 sm:pl-4 shadow-[0_12px_30px_-12px_rgb(0_0_0/0.7)]">
          <span className="max-sm:[&_img]:h-[22px] max-sm:[&_img]:w-auto"><BrandLogo /></span>
          <nav aria-label="Main" className="flex items-center gap-1 text-sm font-medium text-night-800">
            <a href="#how-it-works" className="hidden min-h-11 items-center rounded-lg px-3 hover:bg-night-950/5 md:inline-flex">How it works</a>
            <a href="#samples" className="hidden min-h-11 items-center rounded-lg px-3 hover:bg-night-950/5 md:inline-flex">Samples</a>
            <a href="#questions" className="hidden min-h-11 items-center rounded-lg px-3 hover:bg-night-950/5 md:inline-flex">Questions</a>
            <Link href="/login" className="inline-flex min-h-11 items-center whitespace-nowrap rounded-lg px-2.5 hover:bg-night-950/5 sm:px-3">Sign in</Link>
            <a href="#find" className="gw-press inline-flex min-h-11 items-center whitespace-nowrap rounded-xl bg-night-900 px-3.5 text-dawn-50 hover:bg-night-700 sm:px-4">Find<span className="max-[26rem]:hidden">&nbsp;my website</span><span className="min-[26rem]:hidden">&nbsp;mine</span></a>
          </nav>
        </div>
      </header>

      <main>
        {/* Hero: the offer, the real lookup, and the moment the owner is in. */}
        <section className="mx-auto grid max-w-6xl items-center gap-12 px-5 pb-20 pt-9 md:pt-20 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.05fr)] lg:gap-12 lg:pb-28">
          <div>
            <h1 className="font-display text-[2.6rem] font-extrabold leading-[1] tracking-[-0.03em] text-balance sm:text-6xl lg:text-[4.1rem]">
              Your business website is already built. <span className="text-mango-400">Claim it free.</span>
            </h1>
            <p className="mt-6 max-w-lg text-lg leading-relaxed text-dawn-200">
              {helper && <><strong className="font-semibold text-dawn-50">A free website that answers your customers for you.</strong>{" "}</>}
              Got a text or an email from us? Your website is ready, and nobody else can see it until you say so.
            </p>
            <div id="find" className="mt-9 scroll-mt-28">
              <FindForm />
              <p className="mt-3 text-sm text-dawn-400">The address is in the text or email we sent you.</p>
              <div className="mt-6 flex flex-wrap items-center gap-3">
                <Link href="/get-started" className="inline-flex min-h-12 items-center rounded-xl px-5 text-base font-semibold text-dawn-50 ring-2 ring-inset ring-white/25 gw-press hover:bg-white/5 hover:ring-white/40">
                  No message? Get a free website
                </Link>
                <a href="#samples" className="inline-flex min-h-12 items-center rounded-xl px-4 text-base font-semibold text-dawn-200 underline decoration-white/30 decoration-2 underline-offset-4 hover:text-dawn-50">See sample sites</a>
              </div>
            </div>
          </div>
          <HeroScene />
        </section>

        {/* The idea at world scale: a turning globe, with sample activity landing on towns. */}
        <section aria-labelledby="towns-heading" className="border-t border-white/10">
          <div className="mx-auto grid max-w-6xl gap-4 px-5 pt-16 lg:grid-cols-2 lg:items-end lg:pt-20">
            <h2 id="towns-heading" className={h2}>Every local business deserves to be found.</h2>
            <p className="max-w-md text-base leading-relaxed text-dawn-200 lg:justify-self-end">
              We look for local businesses that customers can&apos;t find online, build each one a website, and tell
              the owner. We are starting in the Philippines. The activity on the globe is a sample.
            </p>
          </div>
          <LandingGlobe />
        </section>

        {/* Who it is for, in place of a logo wall: the trades themselves. */}
        <section aria-label="The kinds of businesses we build for" className="border-y border-white/10 bg-night-800 py-5">
          <div className="overflow-hidden [mask-image:linear-gradient(to_right,transparent,black_8%,black_92%,transparent)]">
            <ul className="gw-ticker flex w-max gap-10 whitespace-nowrap pr-10 text-base font-medium text-dawn-300">
              {[...TRADES, ...TRADES].map((trade, i) => (
                <li key={i} aria-hidden={i >= TRADES.length} className="flex items-center gap-10">
                  {trade}<span aria-hidden="true" className="size-1.5 rounded-full bg-ribbon-coral" />
                </li>
              ))}
            </ul>
          </div>
        </section>

        {/* Two ways in, one route. */}
        <section id="how-it-works" className="mx-auto max-w-6xl scroll-mt-24 px-5 py-20 lg:py-28">
          <div className="grid gap-10 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)] lg:items-end">
            <h2 className={h2}>One website. Two ways to get it.</h2>
            <div className="grid gap-8 sm:grid-cols-2">
              <div>
                <h3 className="font-display text-xl font-bold">We found you</h3>
                <p className="mt-2 text-base leading-relaxed text-dawn-200">We saw your business listed but not online, built your site, and sent you a private link.</p>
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
        <section className="bg-night-800 py-20 lg:py-28">
          <div className="mx-auto grid max-w-6xl gap-16 px-5 lg:gap-24">
            <div className="grid items-center gap-8 lg:grid-cols-2 lg:gap-16">
              <div>
                <h2 className={h2}>Change anything, from your phone.</h2>
                <p className="mt-5 max-w-md text-lg leading-relaxed text-dawn-200">Your name, your menu or services, your hours, your photos. Edit them yourself, any time. No one to call, nothing to install.</p>
              </div>
              <EditDemo />
            </div>
            <div className="grid items-center gap-8 lg:grid-cols-2 lg:gap-16">
              <div className="lg:order-2">
                <h2 className={h2}>{helper ? "It answers customers while you work." : "Customers can finally reach you."}</h2>
                <p className="mt-5 max-w-md text-lg leading-relaxed text-dawn-200">
                  {helper
                    ? "A visitor asks about your hours on Sunday night. Your site answers from the details you confirmed, and anything it can't answer waits for you with the visitor's number. Every site also has a call button and a message form."
                    : "Every site has a call button and a message form. Inquiries land in one place, so a question on Sunday night is waiting for you on Monday morning."}
                </p>
              </div>
              <InboxDemo helper={helper} />
            </div>
          </div>
        </section>

        {/* The proof we actually have: real generated sites, labelled as samples. */}
        <section id="samples" className="scroll-mt-24 py-20 lg:py-28">
          <div className="mx-auto grid max-w-6xl gap-4 px-5 lg:grid-cols-2 lg:items-end">
            <h2 className={h2}>Made for one business at a time.</h2>
            <p className="max-w-md text-base leading-relaxed text-dawn-200 lg:justify-self-end">Each site is built around the business&apos;s own name, services and town. These three were made for sample listings, so you can see what yours looks like.</p>
          </div>
          <ul className="mx-auto mt-12 flex max-w-6xl snap-x snap-mandatory scroll-px-5 gap-5 overflow-x-auto px-5 pb-4 lg:grid lg:grid-cols-3 lg:overflow-visible lg:pb-0" aria-label="Sample websites">
            {SAMPLES.map((s) => (
              <li key={s.slug} className="w-[82%] max-w-sm shrink-0 snap-start sm:w-[60%] lg:w-auto lg:max-w-none">
                <figure>
                  <div className={cx("rounded-t-xl px-4 pb-3 pt-3.5", s.board)}>
                    <div className="font-display text-xl font-bold leading-tight tracking-[-0.01em]">{s.name}</div>
                    <div className="mt-0.5 text-sm opacity-90">{s.trade} · {s.place}</div>
                  </div>
                  <div className="overflow-hidden rounded-b-xl bg-white ring-1 ring-white/10">
                    {s.phone && (
                      <Image src={`/examples/${s.slug}-phone.png`} alt={`The homepage ${BRAND} generated for ${s.name}, on a phone`} width={780} height={1688}
                        sizes="80vw" className="block aspect-[4/5] w-full object-cover object-top lg:hidden" />
                    )}
                    {/* No phone capture for this one: show the left of the desktop capture at a readable size. */}
                    <Image src={`/examples/${s.slug}-desktop.png`} alt={`The homepage ${BRAND} generated for ${s.name}`} width={1920} height={1200}
                      sizes="(min-width: 1024px) 22rem, 160vw"
                      className={cx("w-full", s.phone ? "hidden h-auto lg:block" : "block aspect-[4/5] object-cover object-left-top lg:aspect-auto lg:h-auto")} />
                  </div>
                  <figcaption className="mt-3 flex items-center justify-between gap-3 text-sm">
                    <span className="truncate text-dawn-300">Made for a sample listing</span>
                    <span className="shrink-0 rounded-full bg-night-700 px-2.5 py-0.5 text-xs font-medium text-dawn-200 ring-1 ring-white/10">Sample</span>
                  </figcaption>
                </figure>
              </li>
            ))}
          </ul>
        </section>

        {/* Plans: live prices from the API. */}
        {(plans.length > 0 || plansFailed) && (
          <section className="mx-auto max-w-6xl px-5 pb-20 lg:pb-28">
            <div className="grid gap-4 lg:grid-cols-2 lg:items-end">
              <h2 className={h2}>The website is free. Add AI staff when you need them.</h2>
              <p className="max-w-md text-base leading-relaxed text-dawn-200 lg:justify-self-end">
                {helper
                  ? "The free site is yours to keep, with an AI assistant that answers your visitors up to a monthly allowance. Paid plans add your own domain, business email, bookings, follow-ups, and an assistant with no monthly limit."
                  : "The free site is yours to keep. Paid plans add your own domain, business email, bookings, follow-ups, and an AI assistant with no monthly limit."}
              </p>
            </div>
            {plansFailed ? (
              <div role="alert" className="mt-8 flex flex-wrap items-center gap-x-4 gap-y-3 text-base text-dawn-200">
                <span>We couldn&apos;t load our plans just now. Claiming your website is free.</span>
                <button type="button" onClick={loadPlans} className="gw-press inline-flex min-h-11 items-center rounded-lg px-4 font-semibold text-mango-400 ring-1 ring-white/15 hover:bg-white/5">Try again</button>
              </div>
            ) : (
              <ul className="mt-10 divide-y divide-white/10 border-y border-white/10">
                {plans.map((p) => (
                  <li key={p.code} className="grid gap-x-8 gap-y-1 py-5 sm:grid-cols-[11rem_9rem_1fr] sm:items-baseline">
                    <span className="font-display text-xl font-bold">{p.name}</span>
                    <span className="font-display text-xl font-bold tabular-nums text-mango-400">
                      {p.price_monthly_cents ? money(p.price_monthly_cents, p.currency) : money(0, p.currency)}
                      {p.price_monthly_cents > 0 && <span className="ml-1 font-sans text-sm font-normal text-dawn-300">a month</span>}
                    </span>
                    <span className="text-base leading-relaxed text-dawn-200">{p.description}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        )}

        {/* The owner's questions. */}
        <section id="questions" className="scroll-mt-24 bg-night-800 py-20 lg:py-28">
          <div className="mx-auto grid max-w-6xl gap-10 px-5 lg:grid-cols-[minmax(0,0.8fr)_minmax(0,1.2fr)]">
            <div>
              <h2 className={h2}>Got a message from us?</h2>
              <p className="mt-4 max-w-sm text-base leading-relaxed text-dawn-200">Here&apos;s what business owners usually ask before they claim.</p>
            </div>
            <div className="divide-y divide-white/10 border-y border-white/10">
              {questions(helper).map((item) => (
                <details key={item.q} className="group">
                  <summary className="flex min-h-14 cursor-pointer list-none items-center justify-between gap-4 py-4 text-lg font-semibold [&::-webkit-details-marker]:hidden">
                    {item.q}
                    <svg viewBox="0 0 16 16" aria-hidden="true" className="size-5 shrink-0 text-mango-400 transition-transform duration-300 ease-(--ease-out-expo) group-open:rotate-45">
                      <path d="M8 3v10M3 8h10" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" />
                    </svg>
                  </summary>
                  <p className="max-w-xl pb-5 text-base leading-relaxed text-dawn-200">{item.a}</p>
                </details>
              ))}
            </div>
          </div>
        </section>

        {/* Close with the same real action, on the logo's ribbon. */}
        <section className="px-3 py-16 sm:px-5 lg:py-24">
          <div className="relative isolate mx-auto grid max-w-6xl gap-8 overflow-hidden rounded-[2rem] bg-night-700 px-6 py-14 sm:px-10 lg:grid-cols-2 lg:items-end lg:px-14 lg:py-20">
            <svg aria-hidden="true" viewBox="0 0 1200 420" preserveAspectRatio="xMidYMid slice" className="absolute inset-0 -z-10 size-full">
              <defs>
                <linearGradient id="gw-ribbon-a" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#cf5a47" /><stop offset="1" stopColor="#b63a55" /></linearGradient>
                <linearGradient id="gw-ribbon-b" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stopColor="#b63a55" /><stop offset="1" stopColor="#7440e6" /></linearGradient>
              </defs>
              <rect width="1200" height="420" fill="#4a1fb0" />
              <path d="M-40 300 C 220 120, 420 120, 640 260 S 1060 420, 1260 180 L 1260 460 L -40 460 Z" fill="url(#gw-ribbon-b)" />
              <path className="max-lg:hidden" d="M-40 60 C 160 -40, 360 20, 470 170 C 560 290, 420 400, 300 460 L -40 460 Z" fill="url(#gw-ribbon-a)" />
              <path className="max-lg:hidden" d="M300 460 C 420 400, 560 290, 470 170 C 600 250, 700 330, 760 460 Z" fill="#8a2f6a" opacity="0.55" />
            </svg>
            <h2 className="font-display text-4xl font-bold leading-[1.02] tracking-[-0.03em] text-balance sm:text-5xl">Is your business already on {BRAND}?</h2>
            <div>
              <FindForm />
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
            <p className="mt-4 font-display text-lg font-bold tracking-[-0.01em]">The <span className="text-mango-400">Next Step</span> for Every Business.</p>
            <p className="mt-2 max-w-xs text-base leading-relaxed text-dawn-200">A free website for local businesses that customers can&apos;t find online yet, and AI staff you can add.</p>
          </div>
          <nav aria-labelledby="footer-owners">
            <h2 id="footer-owners" className="text-sm font-semibold text-dawn-50">For business owners</h2>
            <ul className="mt-2 grid">
              {[["#find", "Find your website"], ["/get-started", "Get a free website"], ["#how-it-works", "How it works"],
                ["#questions", "Questions owners ask"], ["/login", "Sign in to manage your site"]].map(([href, label]) => (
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
            <p>© {new Date().getFullYear()} {BRAND} · Part of Guma One</p>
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

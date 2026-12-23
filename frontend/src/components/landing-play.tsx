"use client";

import Image from "next/image";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { cx } from "@/components/ui";
import { money } from "@/lib/api";
import { BRAND, SITE_DOMAIN } from "@/lib/brand";
import type { Plan } from "@/lib/types";

/**
 * The parts of the landing page a visitor can play with. Each one shows itself once when it scrolls into view and
 * then waits for the visitor. Everything in them is sample content, and nothing typed here is saved or sent.
 */

const calm = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** True from the moment the element has come into view. */
function useSeen<T extends Element>(threshold = 0.4) {
  const ref = useRef<T>(null);
  const [seen, setSeen] = useState(false);
  useEffect(() => {
    const node = ref.current;
    if (!node) return;
    const observer = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) { setSeen(true); observer.disconnect(); }
    }, { threshold });
    observer.observe(node);
    return () => observer.disconnect();
  }, [threshold]);
  return [ref, seen] as const;
}

/** One piece of something being put together: it lands `order` beats after the first. */
const land = (order: number) => ({ className: "gw-land", style: { animationDelay: `${order * 90}ms` } });

const chip = "gw-press inline-flex min-h-11 items-center rounded-full px-4 text-base font-medium ring-1";
const chipOn = "bg-mango-400 text-night-950 ring-mango-400";
const chipOff = "bg-night-700 text-dawn-50 ring-white/10 hover:bg-night-600";

// The sample sites take turns: blue, black, deep blue.
const SITE_COLORS = ["bg-brand-600", "bg-ink", "bg-brand-900"];

// The trade, what one shop is called, and what its sample page says.
const TRADES = [
  ["Carinderias", "carinderia", "Come and eat with us", ["Dine-in", "Takeout", "Catering"]],
  ["Auto repair shops", "auto repair shop", "Car repair and servicing", ["Engine repair", "Brakes", "Oil change"]],
  ["Dental clinics", "dental clinic", "Your dentist in town", ["Check-ups", "Extractions", "Braces"]],
  ["Salons", "salon", "Look good, feel good", ["Haircut", "Color", "Nails"]],
  ["Barbershops", "barbershop", "Walk in for a fresh cut", ["Haircut", "Shave", "Beard trim"]],
  ["Hardware stores", "hardware store", "Tools and materials for your build", ["Paint", "Plumbing", "Electrical"]],
  ["Bakeries", "bakery", "Fresh bread every morning", ["Pandesal", "Cakes", "Pastries"]],
  ["Laundry shops", "laundry shop", "Drop it off, pick it up clean", ["Wash and fold", "Dry cleaning", "Pickup"]],
  ["Vulcanizing shops", "vulcanizing shop", "Flat tire? We fix it here", ["Tire repair", "Tire change", "Batteries"]],
  ["Print shops", "print shop", "Printing while you wait", ["Tarpaulins", "Documents", "ID photos"]],
  ["Pharmacies", "pharmacy", "Medicine and everyday needs", ["Prescriptions", "Vitamins", "Baby care"]],
  ["Resorts", "resort", "Bring the whole family", ["Pool", "Cottages", "Rooms"]],
  ["Tailors", "tailor shop", "Made to fit you", ["Uniforms", "Alterations", "Barong"]],
  ["Veterinary clinics", "veterinary clinic", "Good care for your pets", ["Check-ups", "Vaccines", "Grooming"]],
] as const;

/** Type a name, tap a trade, and a small site puts itself together. */
export function TradeBuilder() {
  const [ref, seen] = useSeen<HTMLDivElement>();
  const [name, setName] = useState("");
  const [picked, setPicked] = useState(0);
  const [auto, setAuto] = useState(true);

  // It shows a few trades by itself, then rests; the first touch takes over.
  useEffect(() => {
    if (!seen || !auto || picked === 3 || calm()) return;
    const timer = window.setTimeout(() => setPicked(picked + 1), 3200);
    return () => window.clearTimeout(timer);
  }, [seen, auto, picked]);

  const [, trade, headline, services] = TRADES[picked];
  const shown = name.trim() || `Your ${trade}`;
  const address = shown.toLowerCase().normalize("NFD").replace(/[^a-z0-9\s-]/g, "").trim().replace(/[\s-]+/g, "-") || "your-business";

  return (
    <div ref={ref} className="mx-auto mt-10 grid max-w-6xl grid-cols-[minmax(0,1fr)] gap-8 px-5 lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)] lg:items-center lg:gap-14">
      <div>
        <label htmlFor="shop-name" className="block text-sm font-medium text-dawn-200">Type your business name</label>
        <input id="shop-name" value={name} maxLength={32} autoComplete="off" placeholder={`Your ${trade}`}
          onChange={(e) => { setName(e.target.value); setAuto(false); }}
          className="gw-night mt-2 h-14 w-full max-w-md rounded-xl border-2 border-night-500 bg-dawn-50 px-4 text-base text-night-950 caret-night-700 placeholder:text-night-500 focus:border-night-950 focus:outline-none" />
        <p id="trade-hint" className="mt-6 text-sm font-medium text-dawn-200">Then tap your trade</p>
        <div role="group" aria-labelledby="trade-hint" className="gw-lettering -mx-2 mt-1 flex flex-wrap font-display text-2xl font-bold lg:text-[2rem]">
          {TRADES.map(([label], i) => (
            <button key={label} type="button" aria-pressed={i === picked} onClick={() => { setPicked(i); setAuto(false); }}
              className={cx("gw-press min-h-11 rounded-lg px-2 lg:min-h-12", i === picked ? "bg-mango-400 text-night-950" : "text-dawn-300 hover:text-dawn-50")}>
              {label}
            </button>
          ))}
        </div>
      </div>

      <figure>
        {/* A new trade is a new site, so the pieces land again; typing only changes the words. */}
        <div key={picked} data-testid="built-site" className={cx("gw-night overflow-hidden rounded-2xl text-white shadow-[0_24px_48px_-24px_rgb(0_0_0/0.6)]", !seen && "gw-paused")}>
          <div className="truncate bg-dawn-50 px-5 py-2.5 text-sm text-night-800">{address}.{SITE_DOMAIN}</div>
          <div className={cx("px-5 pb-6 pt-4", SITE_COLORS[picked % SITE_COLORS.length])}>
            <div {...land(0)}>
              <div className="flex items-center justify-between gap-4 border-b border-white/25 pb-3">
                <span className="min-w-0 truncate font-semibold">{shown}</span>
                <span className="shrink-0 rounded-md bg-white px-3 py-1 text-sm font-semibold text-night-950">Call</span>
              </div>
            </div>
            <div {...land(2)}>
              <p className="mt-6 min-h-[2.2em] font-display text-3xl font-bold leading-[1.1] tracking-[-0.02em] text-balance sm:text-4xl">{headline}</p>
            </div>
            <ul className="mt-6 grid grid-cols-3 gap-2 text-center text-sm font-medium">
              {services.map((service, i) => (
                <li key={service} style={land(4 + i).style} className="gw-land grid min-h-16 place-items-center rounded-lg bg-white/15 px-2">{service}</li>
              ))}
            </ul>
            <div {...land(7)}>
              <span className="mt-5 inline-block rounded-lg bg-white px-4 py-2.5 text-sm font-semibold text-night-950">Send a message</span>
            </div>
          </div>
        </div>
        <figcaption className="mt-3 text-sm leading-relaxed text-dawn-300">
          Just a sample. Your real site uses your own services, hours and town.{" "}
          <Link href="/get-started" className="font-semibold text-dawn-50 underline decoration-mango-400 decoration-2 underline-offset-4">Get a free website</Link>
        </figcaption>
      </figure>
    </div>
  );
}

/** The jeepney that drives the route. It sits over the active stop; `back` turns it round. */
export function Jeepney({ stop, back, instant }: { stop: number; back: boolean; instant: boolean }) {
  return (
    <div aria-hidden="true" style={{ transform: `translateX(${stop * 100}%)` }}
      className={cx("mb-1.5 flex w-1/4 justify-center transition-transform ease-(--ease-out-expo)", instant ? "duration-0" : "duration-[1100ms]")}>
      <svg key={stop} viewBox="0 0 112 44" className={cx("h-9 sm:h-12", !instant && "gw-drive", back && "-scale-x-100")}>
        <path d="M14 3h40v5H14z" fill="var(--color-brand-500)" />
        <path d="M5 8h66l9 11h22c3 0 5 2 5 5v9H5z" fill="var(--color-mango-400)" />
        <path d="M3 6.5h70" stroke="var(--color-dawn-50)" strokeWidth="3" strokeLinecap="round" />
        <path d="M5 23h75v3.5H5z" fill="var(--color-dawn-50)" />
        <path d="M5 26.5h75V30H5z" fill="var(--color-brand-500)" />
        <path d="M10 11h10v9H10zM23 11h10v9H23zM36 11h10v9H36zM49 11h10v9H49zM63 11h6l6.5 9H63z" fill="var(--color-night-950)" />
        <path d="M90 23v7M94 23v7M98 23v7" stroke="var(--color-night-950)" strokeWidth="1.5" />
        <circle cx="104" cy="25" r="2.5" fill="var(--color-dawn-50)" />
        <path d="M85 33h25" stroke="var(--color-dawn-200)" strokeWidth="3" strokeLinecap="round" />
        {[22, 90].map((x) => (
          <g key={x} className="gw-wheel">
            <circle cx={x} cy="35" r="7.5" fill="var(--color-night-950)" stroke="var(--color-dawn-200)" strokeWidth="2" />
            <path d={`M${x} 31v8M${x - 4} 35h8`} stroke="var(--color-dawn-200)" strokeWidth="1.5" />
          </g>
        ))}
      </svg>
    </div>
  );
}

const TYPED = ["Lutong bahay, araw-araw", "Mainit na sabaw, araw-araw"];

/** A working stand-in for the portal's editor. It types by itself once, until the visitor takes over. */
export function EditDemo({ helper, sunday, onSunday }: { helper: boolean; sunday: boolean; onSunday: (open: boolean) => void }) {
  const [ref, seen] = useSeen<HTMLDivElement>(0.6);
  const [heading, setHeading] = useState(TYPED[0]);
  const [mine, setMine] = useState(false);

  useEffect(() => {
    if (!seen || mine || calm()) return;
    const [from, to] = TYPED;
    const keep = [...from].findIndex((letter, i) => letter !== to[i]);
    let step = 0;
    const timer = window.setInterval(() => {
      step += 1;
      const left = from.length - step;
      setHeading(left >= keep ? from.slice(0, left) : to.slice(0, keep + keep - left));
      if (keep + keep - left >= to.length) window.clearInterval(timer);
    }, 65);
    return () => window.clearInterval(timer);
  }, [seen, mine]);

  return (
    <div ref={ref} className="gw-night rounded-2xl bg-night-900 p-5 text-dawn-50">
      <label htmlFor="edit-demo" className="text-sm font-medium text-dawn-300">Headline on your homepage</label>
      <input id="edit-demo" value={heading} maxLength={48} onFocus={() => setMine(true)} onChange={(e) => { setMine(true); setHeading(e.target.value); }}
        className="mt-2 h-12 w-full rounded-lg bg-night-950 px-3.5 text-base text-dawn-50 ring-1 ring-white/15 focus:outline-none focus:ring-2 focus:ring-mango-400" />
      <button type="button" role="switch" aria-checked={sunday} onClick={() => onSunday(!sunday)}
        className="mt-2 flex min-h-12 w-full items-center justify-between gap-4 rounded-lg text-left text-base font-medium text-dawn-50">
        Open on Sunday
        <span className={cx("flex h-7 w-12 shrink-0 rounded-full p-1 transition-colors", sunday ? "bg-mango-400" : "bg-night-500")}>
          <span className={cx("size-5 rounded-full transition-transform duration-200 ease-(--ease-out-expo)", sunday ? "translate-x-5 bg-night-950" : "bg-dawn-50")} />
        </span>
      </button>
      <div className="mt-3 overflow-hidden rounded-xl bg-brand-900 px-5 pb-5 pt-3.5 text-white">
        <div className="flex items-center justify-between border-b border-white/20 pb-2.5 text-sm">
          <span className="font-semibold">Kusina ni Aling Rosa</span>
          <span className="rounded-md bg-mango-400 px-2.5 py-1 text-xs font-semibold text-night-950">Call</span>
        </div>
        <div className="mt-4 min-h-[2.4em] font-display text-2xl font-bold leading-tight tracking-[-0.01em] [overflow-wrap:anywhere]">
          {heading || "Your headline"}<span aria-hidden="true" className="gw-caret ml-0.5 inline-block h-[0.9em] w-0.5 translate-y-0.5 bg-mango-400" />
        </div>
        <p key={String(sunday)} className="gw-enter mt-3 text-sm">{sunday ? "Open every day, 6am to 8pm" : "Open Monday to Saturday, 6am to 8pm"}</p>
      </div>
      <p className="mt-3 text-sm leading-relaxed text-dawn-300">
        Try it: change the headline, or close on Sunday.{helper && " The assistant below will know."} This is a sample and nothing is saved.
      </p>
    </div>
  );
}

const ASKS = ["Are you open on Sunday?", "What do you serve?", "Can I order 20 packed lunches for tomorrow?"];

/** The website's assistant, to ask. What the owner's details cover is answered; an order goes to the owner. */
export function ChatDemo({ sunday }: { sunday: boolean }) {
  const [ref, seen] = useSeen<HTMLDivElement>(0.5);
  const [asked, setAsked] = useState(0);
  const [turn, setTurn] = useState(0);
  const [answered, setAnswered] = useState(false);

  useEffect(() => {
    if (!seen) return;
    const timer = window.setTimeout(() => setAnswered(true), calm() ? 0 : 1100);
    return () => window.clearTimeout(timer);
  }, [seen, turn]);

  const waits = asked === 2;
  const answer = [
    sunday ? "Yes, we're open every day, Sunday too, from 6am to 8pm." : "We're closed on Sunday. We're open Monday to Saturday, 6am to 8pm.",
    "Home-cooked food for dine-in and takeout, and we cater too.",
    "I'm not sure about that. Leave your name and phone or email and we'll get back to you.",
  ][asked];

  return (
    <div ref={ref} className="gw-night rounded-2xl bg-night-900 p-5 text-dawn-50">
      <div className="border-b border-white/10 pb-3">
        <div className="font-semibold text-dawn-50">Kusina ni Aling Rosa</div>
        <div className="text-sm text-dawn-300">Automated assistant</div>
      </div>
      <div role="log" aria-label="Sample chat" className="grid min-h-[13rem] content-start gap-3 py-5 text-base leading-snug">
        <p key={`q${turn}`} className={cx("gw-land max-w-[85%] origin-bottom-right justify-self-end rounded-2xl rounded-br-sm bg-mango-400 px-4 py-3 text-night-950", !seen && "gw-paused")}>{ASKS[asked]}</p>
        {answered ? (
          <>
            <p key={`a${turn}${sunday}`} className="gw-land max-w-[85%] origin-bottom-left justify-self-start rounded-2xl rounded-bl-sm bg-dawn-50 px-4 py-3 text-night-900">{answer}</p>
            <p key={`s${turn}`} className={cx("gw-land text-sm font-medium", waits ? "text-mango-300" : "text-dawn-300")} style={{ animationDelay: "350ms" }}>
              {waits ? "Once they leave their details, this waits in your messages." : "Answered while you work."}
            </p>
          </>
        ) : (
          <p className="gw-dots flex w-fit gap-1.5 rounded-2xl rounded-bl-sm bg-dawn-50 px-4 py-4"><span className="sr-only">Typing</span><i /><i /><i /></p>
        )}
      </div>
      <div role="group" aria-label="Ask the assistant" className="flex flex-wrap gap-2 border-t border-white/10 pt-4">
        {ASKS.map((ask, i) => (
          <button key={ask} type="button" aria-pressed={i === asked} onClick={() => { setAsked(i); setTurn(turn + 1); setAnswered(false); }}
            className={cx(chip, "py-2 text-left", chipOff, i === asked && "ring-2 ring-mango-400")}>{ask}</button>
        ))}
      </div>
      <p className="mt-3 text-sm text-dawn-300">Tap a question. This is a sample chat.</p>
    </div>
  );
}

// The sites shown here are real output of the site generator for the sample listings in database/seeds, made with the
// template palettes set to this page's colours (blue, black and white) instead of each trade's own.
// They're labelled as samples on the page; never present them as customers.
const SAMPLES = [
  { slug: "kusina-ni-aling-rosa", phone: true, name: "Kusina ni Aling Rosa", trade: "Carinderia", place: "San Fernando, Pampanga", board: "bg-brand-900 text-white" },
  { slug: "dela-cruz-auto-repair", phone: false, name: "Dela Cruz Auto Repair", trade: "Auto repair shop", place: "Angeles City, Pampanga", board: "bg-night-700 text-white" },
  { slug: "sunrise-dental-care", phone: true, name: "Sunrise Dental Care", trade: "Dental clinic", place: "Malolos, Bulacan", board: "bg-brand-600 text-white" },
];

/** A bare listing on one side, the site we made from it on the other, and a handle to drag between them. */
export function SampleReveal() {
  const [ref, seen] = useSeen<HTMLDivElement>(0.45);
  const [picked, setPicked] = useState(0);
  const [dragged, setDragged] = useState<number | null>(null);
  const cut = dragged ?? (seen ? 8 : 90); // how much of the bare listing still shows, in percent
  const slide = dragged === null && "duration-[2200ms] ease-(--ease-out-expo)";
  const s = SAMPLES[picked];

  return (
    <div className="mx-auto mt-12 max-w-6xl px-5">
      <div role="group" aria-label="Sample websites" className="grid gap-2 sm:grid-cols-3 sm:gap-3">
        {SAMPLES.map((sample, i) => (
          <button key={sample.slug} type="button" aria-pressed={i === picked} onClick={() => {
            setPicked(i);
            setDragged(90); // back to the bare listing, then it sweeps across again
            window.setTimeout(() => setDragged(null), 80);
          }}
            className={cx("gw-press rounded-xl px-4 py-3 text-left", sample.board, i === picked ? "ring-2 ring-mango-400 ring-offset-2 ring-offset-night-900" : "opacity-75 hover:opacity-100")}>
            <span className="block font-display text-lg font-bold leading-tight tracking-[-0.01em]">{sample.name}</span>
            <span className="mt-0.5 block text-sm">{sample.trade} in {sample.place}</span>
          </button>
        ))}
      </div>

      <div ref={ref} className="relative mt-5 aspect-[4/5] overflow-hidden rounded-2xl bg-[#e9e9e9] ring-1 ring-white/10 has-focus-visible:outline-2 has-focus-visible:outline-offset-4 has-focus-visible:outline-mango-400 sm:aspect-[16/10]">
        <div key={s.slug} className="gw-fade absolute inset-0 max-sm:left-[8%]">
          {s.phone && (
            <Image src={`/examples/${s.slug}-phone.png`} alt={`The homepage ${BRAND} generated for ${s.name}, on a phone`} width={780} height={1688}
              sizes="95vw" className="size-full object-cover object-top sm:hidden" />
          )}
          {/* No phone capture for one of them: show the left of the desktop capture at a readable size. */}
          <Image src={`/examples/${s.slug}-desktop.png`} alt={`The homepage ${BRAND} generated for ${s.name}`} width={1920} height={1200}
            sizes="(min-width: 1152px) 70rem, (min-width: 640px) 95vw, 200vw" className={cx("size-full object-cover object-left-top", s.phone && "max-sm:hidden")} />
        </div>
        <div style={{ clipPath: `inset(0 ${100 - cut}% 0 0)` }} className={cx("absolute inset-0 bg-[#e9e9e9] text-night-900 transition-[clip-path]", slide || "duration-0")}>
          <dl className="grid gap-5 py-8 pl-9 text-base sm:gap-7 sm:py-14 sm:pl-24 sm:text-xl">
            {[["Name", s.name], ["Type", s.trade], ["Town", s.place], ["Website", "None"]].map(([term, value]) => (
              <div key={term}>
                <dt className="text-sm text-[#575757] sm:text-base">{term}</dt>
                <dd className={cx("font-semibold", value === "None" && "text-brand-600")}>{value}</dd>
              </div>
            ))}
          </dl>
          <span className="absolute bottom-4 left-9 rounded-full bg-night-900 px-3 py-1.5 text-sm font-medium text-dawn-50 sm:left-24">Before</span>
        </div>
        <span className="absolute bottom-4 right-4 rounded-full bg-mango-400 px-3 py-1.5 text-sm font-medium text-night-950">After</span>
        <span aria-hidden="true" style={{ transform: `translateX(${cut}%)` }} className={cx("absolute inset-0 transition-transform", slide || "duration-0")}>
          <span className="absolute inset-y-0 -left-0.5 w-1 bg-mango-400" />
          <span className="absolute -left-6 top-1/2 -mt-6 grid size-12 place-items-center rounded-full bg-mango-400 text-night-950 shadow-lg">
            <svg viewBox="0 0 24 24" className="size-6"><path d="M9 6l-6 6 6 6M15 6l6 6-6 6" fill="none" stroke="currentColor" strokeWidth="2.25" strokeLinecap="round" strokeLinejoin="round" /></svg>
          </span>
        </span>
        <input type="range" min={0} max={100} value={cut} onChange={(e) => setDragged(Number(e.target.value))}
          aria-label="Drag between the listing and the website" aria-valuetext={`${100 - cut}% of the website showing`}
          className="gw-reveal absolute inset-0 size-full cursor-ew-resize opacity-0" />
      </div>
      <p className="mt-3 text-sm text-dawn-300">Drag the handle. Each site was made for a sample listing. Yours gets colors that suit your trade.</p>
    </div>
  );
}

// What an owner might ask for, and the plan feature that covers it (backend: domains/billing/plans.py).
const NEEDS = [["My own domain", "custom_domain"], ["Business email", "business_email"], ["See how many visit", "analytics"],
  ["Bookings", "booking"], ["A customer list", "customer_database"], ["Automatic follow-ups", "automation"]] as const;

/** Tap what you need and the cheapest plan that covers it lights up. Prices and features come from the API. */
export function PlanFinder({ plans }: { plans: Plan[] }) {
  const [needs, setNeeds] = useState<string[]>([]);
  const match = plans.find((p) => needs.every((need) => p.features[need]));
  const price = (p: Plan) => money(p.price_monthly_cents, p.currency);

  return (
    <div className="mt-10">
      <p id="needs" className="text-base font-medium text-dawn-50">What do you need besides the website?</p>
      <div role="group" aria-labelledby="needs" className="mt-3 flex flex-wrap gap-2">
        {NEEDS.map(([label, key]) => {
          const on = needs.includes(key);
          return (
            <button key={key} type="button" aria-pressed={on} onClick={() => setNeeds(on ? needs.filter((n) => n !== key) : [...needs, key])}
              className={cx(chip, on ? chipOn : chipOff)}>{label}</button>
          );
        })}
      </div>
      <ul className="-mx-3 mt-6 divide-y divide-white/10 border-y border-white/10 sm:-mx-5">
        {plans.map((p) => {
          const on = p === match;
          return (
            <li key={p.code} data-match={on || undefined}
              className={cx("relative grid gap-x-8 gap-y-1 px-3 py-5 transition-colors duration-300 sm:grid-cols-[11rem_9rem_1fr] sm:items-baseline sm:px-5", on && "bg-night-700")}>
              <span aria-hidden="true" className={cx("absolute inset-y-0 left-0 w-1 bg-mango-400 transition-transform duration-300 ease-(--ease-out-expo)", !on && "scale-y-0")} />
              <span className="font-display text-xl font-bold">{p.name}</span>
              <span className="font-display text-xl font-bold tabular-nums text-mango-400">
                {price(p)}
                {p.price_monthly_cents > 0 && <span className="ml-1 font-sans text-sm font-normal text-dawn-300">a month</span>}
              </span>
              <span className="text-base leading-relaxed text-dawn-200">{p.description}</span>
            </li>
          );
        })}
      </ul>
      <p role="status" className="mt-4 min-h-6 text-base text-dawn-200">
        {match && (needs.length === 0 ? `${match.name} is enough to start.`
          : `${match.name} covers that${match.price_monthly_cents ? ` for ${price(match)} a month` : ""}.`)}
      </p>
    </div>
  );
}

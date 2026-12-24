---
name: GumaNext
description: Pearl shell windows in an ube frame. One slides open on the owner's own website; a lit one means someone is waiting.
colors:
  ink: "#21122c"
  paper: "#f0f1f6"
  line: "#dad6e4"
  ube-50: "#f5f2fa"
  ube-100: "#e6ddf1"
  ube-200: "#cbb9df"
  ube-500: "#7e4fab"
  ube-700: "#55267f"
  ube-800: "#431c66"
  ube-900: "#2b1240"
  ube-950: "#1b0a2a"
  lamp-50: "#fff7e9"
  lamp-100: "#ffebc8"
  lamp-200: "#ffd490"
  lamp-700: "#844000"
typography:
  display:
    fontFamily: "Mona Sans, ui-sans-serif, system-ui, sans-serif"
    fontSize: "4rem"
    fontWeight: 600
    lineHeight: 1.04
    letterSpacing: "-0.02em"
  headline:
    fontFamily: "Mona Sans, ui-sans-serif, system-ui, sans-serif"
    fontSize: "3.5rem"
    fontWeight: 600
    lineHeight: 1.08
    letterSpacing: "-0.02em"
  title:
    fontFamily: "Mona Sans, ui-sans-serif, system-ui, sans-serif"
    fontSize: "1.125rem"
    fontWeight: 600
  body:
    fontFamily: "Mona Sans, ui-sans-serif, system-ui, sans-serif"
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.625
rounded:
  pane: "3px"
  control: "6px"
  card: "8px"
  frame: "12px"
components:
  button-primary:
    backgroundColor: "{colors.ube-700}"
    textColor: "#ffffff"
    rounded: "{rounded.control}"
  button-primary-hover:
    backgroundColor: "{colors.ube-800}"
  pane-lit:
    backgroundColor: "{colors.lamp-100}"
    textColor: "{colors.ink}"
  frame:
    backgroundColor: "{colors.ube-900}"
    rounded: "{rounded.frame}"
---

# Design System: GumaNext

**Scope.** Every page: the landing page, the claim journey, sign-in, the owner portal and the staff console. The
tokens and the few special classes are in `frontend/src/app/globals.css`; the shared parts are in
`frontend/src/components/ui.tsx`. Customers' own websites and brand kits have their own colours.

## The idea: "Capiz"

Capiz is the pearly shell set in the sliding windows of old Filipino houses. A window like that keeps a house private
until someone slides it open, which is exactly the offer: the website is already built, and nobody sees it until the
owner says so. At night, a lit window means somebody is there.

- **Pearl** is what everything rests on.
- **Ube** is the frame, and whatever you press.
- **Lamplight** is only for where someone is waiting, or for what is already on.

## Rules

1. **Lamplight is never decoration.** In the portal a `lamp-100` pane (`<Card waiting>`) holds something the owner has
   to act on. If nothing waits, nothing on the page is lit. On the landing page the lit panes are what comes with the
   free website, and the owner's address over the window. Warnings share the same warm scale, and always say what is wrong in words.
2. **Ube-700 is the action colour.** Filled buttons, links (always underlined in text), progress and chart columns.
3. **The shell pattern is a surface, never a background for words.** `.capiz` (day) and `.capiz-night` (night) sit
   beside text or around a solid panel. The words are always on a solid colour.
4. **Panes share edges.** Inside a frame, parts meet at one hairline (`.lattice`) instead of floating as separate cards.
5. **One family, two voices.** Mona Sans throughout. Headings use its wide cut (`font-display`, 118% width, weight 600);
   everything else is the normal width.
6. **Equal-width figures only in tables.** In this family they are typewriter figures, wrong at headline size.
7. **The logo is one colour**: ube-900 on light, white on dark (`BrandLogo`, a mask over the supplied artwork, which is
   unchanged in `public/brand/`).
8. Colour never carries the meaning alone: every state says it in words.

## Landing page

- **The window** (`components/capiz-window.tsx`) is the opening. Words sit in its fixed side; the other side slides open
  once, to 74%, over a real generated site. It can be dragged, or moved with the arrow keys. The typed address appears
  over it.
- **Samples** are three windows in one frame. Opening one closes the others.
- **How it works** is the same window four times, a little further open at each step: Built, Shown to you, Claimed, Live.
- **AI for Business** is the night: a chat whose answer changes with the Sunday switch, and each problem with the plan
  that covers it. What is promised depends on `useFreeHelper`.
- **Plans** is a ruled list with prices from the API. **Questions** are ruled rows that open to their own height.

## Portal

- Wide screens: a rail of sections on pearl, and the overview as one frame of panes. Who is waiting comes first.
- Phones: a dark bar at the bottom with Overview, Inquiries, Assistant and Bookings; the rest and "Sign out" are under
  "More". The panes become one list: waiting, numbers, first steps, visits, needs, messages.
- The staff console uses the same rail, colours and controls, and stays denser.

## Reading and access

- Contrast, measured: body text 7.3:1 on pearl, muted text 5.4:1 at its lowest, white on ube-700 10.7:1, field edges 4:1.
- Owner pages have 16px text in fields 48px high. In the claim journey nothing to tap is under 44px, and no text under 14px.
- Focus is a 2px ube ring; on the claim pages it has a lit band inside it, and on dark surfaces it is lamp-200.
- Movement only with `prefers-reduced-motion: no-preference`. Without it the window is simply open.

## Don't

- Don't light a pane to draw attention to something nobody is waiting for.
- Don't put text straight on the shell pattern.
- Don't add a second accent, a gradient or a shadow to a panel. The phone bar is the only thing that floats.
- Don't set small labels in capitals.

---
name: GumaNext
description: A hall of glowing arches at night, with AI agents passing through as lights. It leads out to the owner's own website in daylight.
colors:
  ink: "#0c1830"
  paper: "#eef2f7"
  line: "#d0d9e6"
  night: "#04143c"
  glow: "#1f6be0"
  ube-50: "#eef4fc"
  ube-100: "#d3e2f6"
  ube-200: "#a7c2e7"
  ube-500: "#2361c6"
  ube-700: "#0a398b"
  ube-800: "#052c70"
  ube-900: "#021b4b"
  ube-950: "#021032"
  lamp-50: "#eef8ff"
  lamp-100: "#d3ebff"
  lamp-200: "#8fd0ff"
  lamp-700: "#004a7c"
typography:
  display:
    fontFamily: "Unbounded, Mona Sans, ui-sans-serif, system-ui, sans-serif"
    fontSize: "4.25rem"
    fontWeight: 500
    lineHeight: 1.04
    letterSpacing: "-0.045em"
  headline:
    fontFamily: "Unbounded, Mona Sans, ui-sans-serif, system-ui, sans-serif"
    fontSize: "3.25rem"
    fontWeight: 500
    letterSpacing: "-0.045em"
  body:
    fontFamily: "Mona Sans, ui-sans-serif, system-ui, sans-serif"
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.625
rounded:
  control: "6px"
  card: "8px"
  panel: "16px"
  sheet: "28px"
components:
  button-primary:
    backgroundColor: "{colors.glow}"
    textColor: "#ffffff"
    rounded: "{rounded.control}"
  button-primary-hover:
    backgroundColor: "{colors.ube-500}"
  card-waiting:
    backgroundColor: "{colors.lamp-100}"
    textColor: "{colors.ink}"
  rail:
    backgroundColor: "{colors.night}"
    textColor: "{colors.ube-100}"
---

# Design System: GumaNext

**Scope.** Every page: the landing page, the claim journey, sign-in, the owner portal and the staff console. The
tokens and the few special classes are in `frontend/src/app/globals.css`; the shared parts are in
`frontend/src/components/ui.tsx`. Customers' own websites and brand kits have their own colours.

## The idea: "Gateway"

GumaNext is the way in to AI for a small business. You stand in a hall of glowing arches at night. The lights going
through it are AI agents: some carry a question in, some carry an answer out. At the far end is daylight, and in it the
owner's own website.

- **Night** (dark blue) is the hall: openings, rails and bars.
- **Glow** (the blue the light gives off) is the one main action.
- **Daylight** (paper and white) is where people read, fill in and work.
- **Ice blue** marks what waits for someone.

The names `ube-*` and `lamp-*` in the code come from the look before this one. They now hold blues.

## Rules

1. **The opening picture is approved as it is.** `Gateway` in `components/scenes.tsx` is drawn live. Don't change it
   without asking the owner of the product. `public/brand/gateway*.webp` are stills of it, for reduced motion and for
   browsers that can't draw it: if the picture ever changes, they must too.
2. **Glow is for the main action**, with white text. Links in text are `ube-700` and always underlined.
3. **Ice blue is never decoration in the portal.** `<Card waiting>` holds something the owner has to act on. If nothing
   waits, nothing is lit. Warnings use the same scale and say what is wrong in words.
4. **No yellow, and no second accent.** Red is only for errors.
5. **Words on the moving picture need their own dark ground**, as the claim pages and "Private" have. Measure against
   the bright end of what passes behind them, not the average.
6. **Two faces.** Unbounded for headings, prices and big numbers, in one weight (500), set close. Mona Sans for
   everything else. `.font-display` sets weight and spacing, and beats Tailwind's classes for both.
7. **Equal-width figures only in tables.** In Mona Sans they are typewriter figures, wrong at headline size.
8. **The logo keeps its own colours** (`BrandLogo`). Its cyan belongs to the logo and is not used for anything else. On
   light surfaces "Guma" is ube-900 and "Next" is glow, because white and cyan can't be read there.
9. Colour never carries the meaning alone: every state says it in words.

## Landing page

- **The gateway** is the opening: the headline, one sentence and the address lookup, on the left of the light.
- **Samples** come up out of the gate into daylight. Only the first scrolls itself; one picked by hand starts at its top.
- **How it works** is four arches (`components/step-scenes.tsx`), each with more light in it: Built, Shown to you,
  Claimed, Live.
- **AI for Business** is a chat whose answer changes with the Sunday switch, and each problem with the plan that covers
  it. What is promised depends on `useFreeHelper`.
- **Plans** stand in the daylight hall, Free with the night inside its card. Prices come from the API.
- **Questions** are panels that open to their own height.

## Claim journey and sign-in

- `ClaimShell`: a band of the gateway across the top, and what the owner came for standing in its light. On the private
  link that is their own website, high enough to be seen on a phone's first screen. A page without a title has the light
  over its card.
- `SignInShell`: the whole gateway with a white sheet beside it; on a phone the sheet rises into it.

## Portal and staff console

- Wide screens: a night rail with rounded corners, and daylight behind the pages. In the portal, who is waiting comes first.
- Portal on phones: a dark bar at the bottom with Overview, Inquiries, Assistant and Bookings; the rest and "Sign out"
  are under "More".
- The staff console has the same rail, in five groups in the order the work happens, and stays denser. On phones the rail
  is a menu button that names the current section, and lists of records are cards (`<Table stack>`): the first cell is
  the title and the buttons are always in view. Tables of figures to compare still slide sideways.
- When the live website doesn't show a saved change yet, the page says so (`SiteWaiting`). Never say "live" before it is.

## Movement

- Everything that moves is the live gateway, or is tied to the scroll or to something the person did.
- Only with `prefers-reduced-motion: no-preference`, and scroll effects only where the browser has them. Without either,
  each thing stands where it ends up.

## Reading and access

- Contrast, measured: body text 10.1:1 on paper, muted text 5.6:1 at its lowest, white on glow 5.0:1, field edges 4:1,
  rail text 13.7:1.
- Owner pages have 16px text in fields 48px high. In the claim journey nothing to tap is under 44px, and no text under 14px.
- Focus is a 2px dark ring; on the claim pages it has a lit band around it, and on the rails it is white.

## Don't

- Don't put text straight on the picture without a dark ground.
- Don't light a card for something nobody is waiting for.
- Don't use Unbounded for sentences.
- Don't set small labels in capitals.

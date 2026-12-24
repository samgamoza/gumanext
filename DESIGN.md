---
name: GumaNext
description: Black landing page with light gray bands where a text message opens into the owner's own website.
colors:
  night-950: "#000000"
  night-900: "#000000"
  night-800: "#141414"
  night-700: "#262626"
  night-600: "#404040"
  night-500: "#6b6b6b"
  dawn-50: "#ffffff"
  dawn-200: "#d4d4d4"
  dawn-300: "#b3b3b3"
  dawn-400: "#949494"
  mango-400: "#f1b93b"
  mango-300: "#f7cf6a"
  blue-50: "#eef5ff"
  blue-100: "#d3e4ff"
  blue-500: "#1a6dff"
  blue-600: "#0057d9"
  blue-700: "#0046b0"
  blue-900: "#002a6b"
  day: "#f1f1f1"
typography:
  display:
    fontFamily: "Bricolage Grotesque, ui-sans-serif, system-ui, sans-serif"
    fontSize: "6rem"
    fontWeight: 800
    lineHeight: 0.95
    letterSpacing: "-0.02em"
  headline:
    fontFamily: "Bricolage Grotesque, ui-sans-serif, system-ui, sans-serif"
    fontSize: "3rem"
    fontWeight: 700
    lineHeight: 1.05
    letterSpacing: "-0.025em"
  title:
    fontFamily: "Bricolage Grotesque, ui-sans-serif, system-ui, sans-serif"
    fontSize: "1.25rem"
    fontWeight: 700
    lineHeight: 1.4
  body-lead:
    fontFamily: "ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, Helvetica Neue, Arial, sans-serif"
    fontSize: "1.125rem"
    fontWeight: 400
    lineHeight: 1.625
  body:
    fontFamily: "ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, Helvetica Neue, Arial, sans-serif"
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.625
  label:
    fontFamily: "ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, Helvetica Neue, Arial, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 500
    lineHeight: 1.43
rounded:
  lg: "8px"
  xl: "12px"
  2xl: "16px"
  3xl: "24px"
  band: "32px"
  full: "9999px"
spacing:
  gutter: "20px"
  section: "80px"
  section-lg: "112px"
  container: "1152px"
components:
  button-mango:
    backgroundColor: "{colors.mango-400}"
    textColor: "{colors.night-950}"
    rounded: "{rounded.xl}"
    padding: "0 24px"
    height: "56px"
  button-mango-hover:
    backgroundColor: "{colors.mango-300}"
  button-night:
    backgroundColor: "{colors.night-900}"
    textColor: "{colors.dawn-50}"
    rounded: "{rounded.xl}"
    padding: "0 16px"
    height: "44px"
  button-night-hover:
    backgroundColor: "{colors.night-700}"
  address-field:
    backgroundColor: "{colors.dawn-50}"
    textColor: "{colors.night-950}"
    rounded: "{rounded.xl}"
    padding: "0 16px"
    height: "56px"
  nav-capsule:
    backgroundColor: "{colors.dawn-50}"
    textColor: "{colors.night-800}"
    rounded: "{rounded.2xl}"
    padding: "8px 8px 8px 16px"
  route-panel:
    backgroundColor: "{colors.night-800}"
    textColor: "{colors.dawn-200}"
    rounded: "{rounded.3xl}"
    padding: "40px"
  demo-card:
    backgroundColor: "{colors.night-800}"
    textColor: "{colors.dawn-50}"
    rounded: "{rounded.2xl}"
    padding: "20px"
  chip-night:
    backgroundColor: "{colors.night-700}"
    textColor: "{colors.dawn-50}"
    rounded: "{rounded.full}"
    padding: "6px 12px"
  closing-band:
    textColor: "{colors.dawn-50}"
    rounded: "{rounded.band}"
    padding: "80px 56px"
---

# Design System: GumaNext

**Scope.** This system covers the public landing page (`frontend/src/app/page.tsx`, the `.gw-landing` root) and, in its daylight form, the claim journey (`.theme-claim`; see "Daylight" below). The admin dashboard, customer portal and sign-in were not redesigned. They run on an older system that lives in the same `frontend/src/app/globals.css` (the `brand-*` green and `.theme-gn` violet scales, `ok-*`, `coral-*`, `ink`, `paper`, `line`, and the GumaNext logos). Nothing here describes them.

## Overview

**Creative North Star: "The Night Route"**

The page is a night street seen from far above, with one country lit. The ground is true black, balanced by light gray bands, the type is white, and a single mango yellow marks the offer and the action that claims it. Behind the hero a dotted globe sways slowly around the Philippines in a blue glow, dim enough to read over. Beside the headline stands one phone, where a text arrives and its link opens into a real generated site.

Sequence is carried by a route line with four stops, the way a jeepney route is read: a thin track, ringed stops, and one mango dot that moves along it. Everything the page claims is shown as the thing itself (the address field, the SMS bubble, the six-digit code, the inbox, the editable headline) and every one of those is labelled as a sample.

**Key Characteristics:**
- True black bands alternate with light gray ones. The hero is always black.
- One accent, mango, for the primary action, the current position and the Philippines on the globe.
- No large bright surface: a full mango board was tried in the hero and was hard on the eyes.
- Blue is the globe, its glow and the depicted sites. Everything else that isn't mango is black, white or gray.
- A black capsule with a hairline ring carries the light-lettered logo and navigation.
- Bricolage Grotesque for headings, names and prices; the system sans for everything read at length.
- Panels are separated by a tonal step and a hairline ring, not by shadow.

## Colors

**The whole product uses four colours: black, blue, white and yellow, with grays between black and white.** No brown, purple, green or red anywhere, the landing page, claim pages, sign-in, portal and staff console included. `@theme` in `globals.css` redefines Tailwind's own scales (`stone`, `amber`, `red`, `sky`, `ok`, `brand`), so using one of them can't bring another hue in. The only other colours on screen belong to customers' own sites and brand kits.

### Primary
- **Mango** (`mango-400`, #f1b93b): the fill of the main button, the Philippines on the globe, action links and plan prices on black, the focus ring on black, the route dot and reached stops, the picked trade.
- **Mango Light** (`mango-300`, #f7cf6a): hover fill of the mango button and the form hint text.

### Blue
- **Blue** (`brand-600`, #0057d9; hover `brand-700`, #0046b0): links, selection, focus and buttons outside the landing page; 6:1 with white.
- **Deep Blue** (`brand-900`, #002a6b) and **Bright Blue** (`brand-500`, #1a6dff): depicted sites, the jeepney's stripes, progress bars, the globe.
- **Pale Blue** (`brand-50`, `brand-100`): reassurance and "saved" notices, selected rows.

### States
Success is blue on pale blue, a note is blue on white, a warning is black on pale yellow, and an error is black on light gray inside a black border. Colour never carries the meaning alone: every state says it in words.

### On black (`.gw-landing`, and `.gw-night` for a dark object on a light band)
- **Night Ground and Night Deep** (`night-900`, `night-950`, #000): the page, the footer, the phone bezel, text on mango and on white.
- **Night Panel** (`night-800`, #141414): raised panels (route panel, opt-out note).
- **Night Chip** (`night-700`, #262626): chips, the plan that fits.
- **Night Line** (`night-600`, #404040): the route track, the scrollbar thumb, the address suffix.
- **Night Muted** (`night-500`, #6b6b6b): unreached route stops, field borders and placeholder text.
- **Dawn** (`dawn-50`, #fff): primary text, and the light surface of the address field, the menu button and the message bubble.
- **Dawn Soft** (`dawn-200`, #d4d4d4), **Quiet** (`dawn-300`, #b3b3b3), **Faint** (`dawn-400`, #949494): body copy, captions, helper lines.
- **Hairline** (white at 10%): borders, dividers and panel rings.

### On light gray (`.gw-day`)
- **Band** (`night-800`, #f1f1f1); a raised surface on it, such as an answer, is white (`night-700`).
- **Text** black, then #404040 (`dawn-200`) and #575757 (`dawn-300`, 6.4:1 on the band). Hairlines are black at 10%.
- Set `text-dawn-50` on the element that carries `.gw-day` or `.gw-night`: a child inherits the computed colour, not the variable.

### Named Rules
**The One Mango Rule.** Mango is the only accent for actions on the landing page. It fills the primary action, marks the current position and the offer, and no second accent competes with it.

**The Mango On Light Rule.** Mango text is about 1.6:1 on light gray. There it may only be a fill behind black text or an underline; words, icons and the focus ring are black.

**The Solid Yellow Rule.** Yellow is never see-through over black and never blended with it: faded yellow is brown.

### Daylight: the claim journey
The private claim page, claim by address, verification and "Get a free website" are read on a phone outdoors, so they keep a light page. `.theme-claim` sits beside `.theme-gn`.

- **Page** light gray (#f5f5f5); **cards** white with a hairline (#e4e4e4). The page behind the column changes too (`html:has(.theme-claim)`).
- **Type** black (#111), then #404040, #525252 and #666 (5.3:1 on the page, the lightest allowed for text). Control borders #8a8a8a.
- **Size** nothing under 14px (`--text-xs` is remapped) and nothing tappable under 44px; a link inside a sentence gets its height from vertical padding.
- **Mango** fills the one main action on each screen and nothing else. A second action is Night Ground with Dawn text (get-started) or a white button with a hairline.
- **Selection, links, the owner's chat bubble** Blue.
- **Focus** a 2px Night Ground outline with a 2px mango band inside it. Mango alone is 1.7:1 on Dawn and can't be seen.

## Typography

**Display Font:** Bricolage Grotesque (weights 500 to 800 loaded through `next/font`, exposed as `font-display`), falling back to the system sans.
**Body Font:** the system sans stack (`ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, Helvetica Neue, Arial`).

Bricolage is heavy, tight and slightly irregular, which gives the headings the feel of painted shop lettering. The system sans keeps long copy fast and familiar on a phone.

### Hierarchy
- **Display** (800, condensed to 75% width with `.gw-lettering`, 3.4rem on phones, 4.5rem from 640px, 6rem from 1024px, line-height 0.95, tracking -0.02em, balanced wrap): the hero headline, squeezed the way a sign painter fits a name to a board. "Claim it free." is its second line at 55% of that size, never a second colour. The list of trades uses the same width at 1.5rem to 2.25rem.
- **Headline** (700, 2.25rem on phones, 3rem from 640px, line-height 1.05, tracking -0.025em, balanced wrap): one per section. The closing band tightens it to line-height 1.02 and -0.03em.
- **Title** (700, 1.25rem): the two entry routes, plan names and prices, sample site names (line-height 1.25, tracking -0.01em on the sample boards).
- **Body Lead** (400, 1.125rem, line-height 1.625, measure capped near 28rem to 32rem): the paragraph under a headline. Question summaries use this size at weight 600.
- **Body** (400, 1rem, line-height 1.625): supporting copy, plan descriptions, answers, footer links.
- **Label** (500 to 600, 0.875rem): form labels, navigation, chips, footer headings. 0.75rem is used for captions, timestamps and sample notes.

### Named Rules
**The Two Voices Rule.** Bricolage speaks only in headings, names and prices. Any sentence a person reads through is set in the system sans.

## Layout

A single centred column 1152px wide (`max-w-6xl`) with a 20px gutter. The header and the closing band sit slightly wider, with a 12px gutter that grows to 20px from 640px.

Sections are full-bleed bands of black or light gray (light: free websites, edit and chat, questions), with 80px of vertical padding that grows to 112px from 1024px.

Most sections are two columns from 1024px, with the headline on one side and the paragraph or demo on the other, usually bottom-aligned; column ratios are uneven where the right side carries the object (routes 1 to 1.1, questions 0.8 to 1.2). Below 1024px everything stacks in source order with 32px to 56px gaps. The sample sites are a three-column grid on desktop and a horizontal snap scroller on phones (cards 82% wide, 60% from 640px). Plans are a ruled list, not cards: three baseline-aligned columns (11rem, 9rem, remainder) from 640px. The "AI for Business" list above them is ruled the same way from 1024px: the owner's problem, what GumaNext does about it, and the plan in mango.

Breakpoints in use: 640px, 768px and 1024px (navigation links appear). Tap targets are at least 44px high; the main field and button are 56px.

## Elevation & Depth

Depth is tonal. A panel is one step lighter than the ground it sits on (Night Panel on black) and carries a 1px inset ring of white at 10%. On a light band the demos are solid black, which needs no ring. Shadows are reserved for the things that float above the page: the phone and the sample site in the trade builder.

**Shadow Vocabulary**
- **Phone** (`0 24px 48px -16px rgb(0 0 0 / 0.85)`): the phone in the hero.
- **Dot Halo** (`0 0 0 6px rgb(241 185 59 / 0.2)`): the glow around the route dot.

### Named Rules
**The Ring Before Shadow Rule.** On the night ground a surface is lifted by a tonal step and a hairline ring. A shadow means the object is floating over the page, and only two objects do.

## Shapes

Corners are rounded throughout and grow with the size of the object: 8px for small controls and code digits, 12px for buttons, fields and sample frames, 16px for the capsule and demo cards, 24px for the route panel, 32px for the closing band, and full pills for chips, tags and dots. Message bubbles are 16px with one tight bottom-left corner.

Borders are hairlines: white at 10% for rings and dividers on night, night at 10% on light surfaces. The only heavier strokes are the 2px route track and stop rings, the 2px mango focus border on the address field, and the 2px underline on text links. Icons are drawn inline as 1.75px round-capped strokes (the plus on questions, the arrow on "Back to top").

## Components

### Buttons
- **Mango button:** the one primary action. 56px high, 12px radius, mango fill, Night Deep text at 1rem weight 600, 24px side padding. Hover lightens to Mango Light; active moves down 1px.
- **White button:** the action inside the menu capsule. 44px high, 12px radius, white fill, black text; hover Dawn Soft.
- **Text action:** mango text at weight 600 with at least 44px of height; underline appears on hover (offset 4px). In the hero the links are Dawn with a permanent 2px underline, mango for the main one and white at 30% for the second.
- **Quiet button:** used for "Try again": 44px high, 8px radius, mango text, a white 15% ring, hover fill white at 5%.

### Globe (hero background)
A canvas behind the hero, decoration only: hidden from screen readers and carrying no words. It sways 7 degrees either side of the Philippines over 80s, so the islands never leave, and lights land on Asian towns every few seconds. Its glow runs from rgb(0 98 255 / 0.5) through rgb(0 80 210 / 0.2) to nothing (no red in it, or it reads as purple); land dots are light blue and sea dots a fainter blue. From 1024px it fills the hero, at 22% strength behind the words and full strength beside them; below that it sits behind the headline at 45%, with the islands kept solid. It fades out at its lower edge, rests while off screen, and is one still frame under reduced motion.

### Address field
The signature input: a 56px Dawn field with 12px radius holding the typed name and a fixed `.gumanext.dev` suffix in Night Line. A label in Dawn Soft sits above it. Focus draws a 2px mango border around the whole field. An empty submit shows a hint below in Mango Light with `role="alert"`. On phones the mango button stacks under the field; from 640px it sits beside it.

### Dark input
Used in the edit demo: 48px high, 8px radius, Night Deep fill, Dawn text, a white 15% ring that becomes a 2px mango ring on focus.

### Navigation capsule
A black capsule with 16px radius and a white 15% ring that floats 12px from the top and stays there on scroll. It holds the light-lettered GumaNext wordmark at 28px high, white text links (hover fill white at 10%, 8px radius) and the white button. Section links appear from 1024px; "Sign In" and the button are always present.

### Route (signature component)
A Night Panel with 24px radius and a hairline ring. Four pill tabs sit on a 2px Night Line track, and a mango line fills the track up to the active stop (0.4s, ease-out-expo). The active pill is filled mango with Night Deep text; reached stops keep a mango ring, unreached ones a Night Line ring with Dawn Quiet text. Below a hairline divider, the stop's sentence sits beside the thing that stop produces. Once in view the stops advance every 7s for one lap and rest on "Live"; a tap or the arrow keys take over at once. They do not advance under reduced motion.

### Chips and tags
- **Night chip:** full pill, Night Chip fill, Dawn text at 0.875rem, 6px by 12px padding, hairline ring.
- **Sample tag:** the same pill at 0.75rem weight 500 with Dawn Soft text. Every depicted site and demo carries one or a written "sample" note.
- **Code digit:** 40px by 48px, 8px radius, Night Chip fill, Bricolage tabular numerals at 1.25rem.

### Cards and panels
- **Demo card:** black on a light band (`.gw-night`), 16px radius, no ring, 20px padding (8px for the inbox, whose rows carry their own).
- **Message bubble:** Dawn fill, Night Ground text at 0.875rem, 16px radius with a tight bottom-left corner.
- **Sample sites:** three coloured name boards (the sample businesses' own colours, not this palette) choose which site the before-and-after stage shows; a note below says each was made for a sample listing.
- **Ruled list:** plans and questions are rows between white 10% rules, not cards. The plan that fits turns Night Chip with a mango edge; an answer sits in a white bubble. A question row is at least 56px high; its black plus rotates 45 degrees when open (0.3s, ease-out-expo).

### Closing band
A 32px-radius band on black holding a headline and the address field again, over the logo's ribbon drawn in grays: a #1f1f1f ground, a low #2e2e2e wave, and from 1024px two more folds (#3a3a3a and #343434).

### Motion
One easing curve, ease-out-expo (`cubic-bezier(0.16, 1, 0.3, 1)`), for everything that arrives or moves. The phone plays one 11s sequence, once: the bubble arrives, a mango ring taps the link, the site opens to fill the phone, then it settles back on the message.

Below the hero, each section has one thing to do rather than a fade-in. It shows itself once when it comes into view, then waits for the visitor, and the first touch takes over (`components/landing-play.tsx`):
- **Trade builder:** type a name, tap a trade, and a sample site lands piece by piece (650ms, 90ms apart).
- **Route:** a jeepney drives to the active stop (1.1s), and what that stop produces lands as it arrives.
- **Editor and chat:** the headline types itself once; the Sunday switch changes the assistant's answer in the chat below.
- **Before and after:** a handle sweeps from the bare listing to the generated site (2.2s), then can be dragged or moved with the arrow keys.
- **Plan finder:** tapped needs light up the cheapest plan whose API features cover them.
- **Questions and closing band:** answers open to their own height; the ribbon unfurls with the scroll, and the headline repeats the typed name.

Movement is gated behind `prefers-reduced-motion: no-preference`; without it every section shows its finished state and still answers taps.

## Do's and Don'ts

### Do:
- **Do** keep mango (#f1b93b) as the only accent, and give every primary action the mango button at 56px.
- **Do** set the dark-lettered wordmark on white, and use the light-lettered one (`on="dark"`) on black.
- **Do** balance black sections with light gray (#f1f1f1) ones, and keep the hero black.
- **Do** lift panels on black with Night Panel (#141414) plus a 1px white 10% ring.
- **Do** set headings, names and prices in Bricolage Grotesque at weight 700 or 800 with negative tracking, and running text in the system sans at line-height 1.625.
- **Do** draw the focus ring 2px with a 3px offset: mango on black, black on light surfaces.
- **Do** show a claim as the object itself and label it as a sample.
- **Do** gate every animation behind `prefers-reduced-motion: no-preference` and leave a complete resting state.

### Don't:
- **Don't** add a colour outside black, blue, white and yellow, or fade yellow over black.
- **Don't** place the dark-lettered wordmark straight on black.
- **Don't** put a large light surface in the hero, or mango text on a light band.
- **Don't** put a shadow on a panel that sits in the page; shadows belong to the phone and the trade builder's sample site.
- **Don't** use a second easing curve for arriving or moving elements.
- **Don't** set body copy in Bricolage Grotesque.

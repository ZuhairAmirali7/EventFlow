# EventFlow design direction: "Ticket stub"

Approved by the student on 2026-11-29. This replaces the earlier indigo/Inter look, which was a generic template. The method follows **unslop** by Damir Sokolovsky (@heydamir, CC BY 4.0) and **impeccable** by Paul Bakaus (Apache 2.0). Both skills were used as reference documents.

## Direction (unslop's five lines)
- **Product:** a box office for small and mid-size organizers in Lahore, Karachi and Islamabad. Attendees find an event and reserve seats in a minute, and organizers watch sales and run the door.
- **Character:** punctual, warm, a little festive.
- **World:** printed tickets, gig posters and the box-office window. Paper stock, perforations, serial numbers, stamped dates.
- **Moments (where the richness goes):**
  1. **The ticket.** Two places render a real paper ticket built in code:
     - The home hero shows the *next upcoming event from the live API*.
     - The booking confirmation shows the attendee's ticket.
     
     Each ticket has a stub separated by a perforation (punched half-circle notches at the tear line plus a dashed rule), the date set large in the serif, venue and city, tier, an `EF-XXXXXX` serial in mono, and the QR code on the stub of the booking ticket.
  2. **The sales chart.** The organizer dashboard's main chart shows daily bookings in neutral steps of the ramp, with the accent only on the latest or selected day.
  3. **Event art.** The existing original SVG posters are the only other source of colour.
- **Signature (one detail, used consistently):** the perforation. A dashed tear line with punched notches appears on the ticket moments, on the booking-summary card at checkout, and on the footer of each event card, where it separates the poster from the stub-like detail strip. Serial-style booking references in mono (`EF-7KQ2ZP`) go with it. Nowhere else.

## Modes (impeccable)
- Home / discovery and event detail: **Persuade-leaning**, but still a store. Asymmetric hero, one moment.
- Checkout, bookings and the whole organizer area: **Operate**. Restraint, density and familiar patterns. Brand lives in the details.
- Check-in: **Operate in a dim venue**, so it uses the **dark "door mode"** (ink/graphite dark ramp) chosen from the use scene: an organizer at a door at night on a phone. It has big type and big result states.

## Tokens
### Neutrals: warm paper ramp (light)
| Role | Value |
|---|---|
| Page background | `#f7f4ee` |
| Card / paper | `#fdfbf7` |
| Raised (active row, input bg, hover) | `#efe9df` |
| Hairline | primary text at 8–10% (`rgb(31 27 22 / 0.09)`) |
| Primary text | `#1f1b16` |
| Secondary text | `#5e554a` |
| Muted text / icons | `#7b7266` (meta only) |

The organizer sidebar uses one step deeper than the page, at `#f1ece3`, for the impeccable second neutral layer.

### Door mode (dark, check-in only)
The background is `#12110f`, the card `#1c1a18`, raised surfaces `#262421`, and text `#efe9de` / `#aaa398` / `#8a847a`. The accent there is `#f0703c`, a lighter vermilion used for contrast on dark.

### Accent: vermilion (stamped-ink red-orange)
- `accent` `#c2410c`: primary buttons (white text), selection, the one key figure, focus ring. Contrast on paper is about 5:1 and white on accent is about 5.2:1.
- `accent-hover` `#a8380a`.
- `accent-soft` `#f6e3d6`: selected chip background and the active nav row, with primary text on top.
- The accent covers only a few percent of any screen. Inactive states never use it.

### Semantic (toned down)
- positive `#2f7d4f` (soft bg `#e3efe6`)
- warning `#a5620b` (soft bg `#f5ead3`)
- negative `#b42318` (soft bg `#f7e1dd`)

These are used only for meaning: check-in results, status badges and errors.

### Type
All fonts are self-hosted through `@fontsource`, because the CSP is `'self'` only and no CDN is allowed.
- **Instrument Sans** (400, 500, 600) for the whole interface.
- **Instrument Serif** (400) for large headlines only: the hero headline, the event title on the detail page, the date numerals on tickets, and page titles at 28px and above. Never for labels or buttons.
- **JetBrains Mono** (400, 500) for data only: booking references, ticket serials, counts and timestamps in tables, chart axis labels. It is not a "technical" costume.

| Use | Size / line height | Weight |
|---|---|---|
| Meta, counts | 12 / 16 | 400 (mono welcome) |
| Captions | 13–14 / 20 | 400 |
| Body, nav | 15 / 22 | 400–500 |
| Card figures | 28–32 / 1 | 500 tabular |
| Page title (serif) | 32–36 / 1.15 | 400 |
| Hero headline (serif) | 64–72 desktop, 40 mobile / 1.04 | 400, tracking −0.02em |

Weights stay at 400 and 500, with 600 at most for rare emphasis. There is no 700+, no uppercase tracked labels, no italic for emphasis, and no negative tracking under 16px. Sentence case everywhere. Numbers use `tabular-nums` in one format (`$1,234.50` everywhere money appears).

### Spacing, radius, depth, motion
- **Spacing:** a 4px grid. Nav rows are 36 tall with 2–4 gaps, section labels sit 24 above and 8 below, cards have 20–24 padding, and page edges are 24–32. No arbitrary `[13px]` values.
- **Radius:** controls 8, cards 12, panels and tickets 16, tags 6. Nested radius means inner = outer − padding. Chips are 8, not pills. Avatars and status dots are the only circles.
- **Depth:** paper on paper. Hairline borders, plus `0 1px 2px rgb(31 27 22 / .05)` for cards and `0 12px 32px rgb(31 27 22 / .10)` only for the hero ticket and popovers. There are no coloured shadows or glows.
- **Motion:** one curve, `cubic-bezier(0.22, 1, 0.36, 1)`. 150ms for hover and press, 200ms for menus, and 350ms for the single page entrance (a 8px fade-rise on main content). Press scale is 0.98. There is no `transition-all`, no `hover:scale` on cards and no looping animation. The only exception is the loading skeleton, which may shimmer subtly and is replaced, under reduced motion, with a static tint.

### Browser surfaces
`::selection` uses accent-soft with primary text, `caret-color` is the accent, and the focus ring is a 2px accent ring with a 2px offset in paper. Scrollbars are thin and warm-neutral, and link underlines use `text-underline-offset: 3px`.

## Copy rules
- **Headlines say what this product does:** e.g. "Tickets for what's on in Lahore, Karachi and Islamabad". Never "Find your next great night out".
- **Interface text:** no exclamation marks, no trailing periods on labels, buttons or captions, and no greetings. The sign-in title is "Sign in", not "Welcome back".
- **Changes:** a change says what it is compared with.
- **Disclosure:** payments are always labelled simulated, quietly but visibly.
- **No eyebrows or kickers** above headings (impeccable ban).

## Refused (from both skills)
- Indigo/purple accent, gradients, gradient text, glows or glass.
- An icon in every stat card, or same-size icon+heading+text cards as page structure.
- A one-sided coloured bar on rounded boxes, or pill-everything.
- Section numbers, emoji as icons, sparklines in stat cards.

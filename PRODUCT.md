# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

- **Primary: the owner, a junior full-stack developer in South Africa looking for work.** Uses Offerloop daily on a Windows PC, on a 1920-wide desktop monitor, in its own app window (Edge/Chrome app mode). Copies job adverts from LinkedIn and PNet and decides which to apply for, tailors the CV for each one, and tracks every application.
- **Secondary: hiring managers and recruiters** who see it as a portfolio piece through a static demo with a fictional person (Phase 5). They skim for a couple of minutes and should understand what it does and why it can be trusted.

## Product Purpose

Make a job application fast and trustworthy: from pasting an advert to having a tailored, fact-checked CV PDF ready to send in **under 3 minutes of the user's attention, on one screen**. Waiting for Claude doesn't count, and the user can do other things while it runs.

The owner built an earlier version and abandoned it because every application took too many steps, and because its CV tailoring couldn't be trusted. Success means using Offerloop for every real application instead of doing the tailoring elsewhere.

## Positioning

- **Tailoring that can't invent.** Every tailored line points to the facts it came from, and code checks every number, technology, employer, name and date against those facts. Lines that fail are blocked, with the reason shown.
- **Scores calculated in code,** from Claude's per-requirement judgements, so the same advert always gives the same score, with a breakdown you can open.
- **Runs on the owner's Claude Pro subscription** through Claude Code, with a daily call limit, one call at a time, and nothing called automatically.
- Local and private: all personal data stays on the owner's PC.

## Operating Context

- Core flow on the Job screen: paste (Ctrl+V anywhere, or "New job") → Analyse (one click) → review three panels (Score, What's missing, Tailored CV) → Download PDF → Mark as applied.
- Analysis takes around a minute; it runs in the background and queues. The user may paste the next job or leave the screen meanwhile.
- Pasted text is messy (site menus, "similar jobs"). The full advert is kept forever.
- Launched from a desktop icon; runs offline except for Claude calls.

## Capabilities and Constraints

- Phase 1 screens: job list, Job screen, Master CV, Settings. Later phases add Today, Pipeline, Stats and a light game layer (XP, weekly streak).
- Terminology: **verdict** (Apply / Apply with changes / Skip), **match score** (0–100), **chance of contact** (Low / Fair / Good, always labelled "Estimate", never a percentage), **fact**, **master CV version**, **blocked line**, **override**.
- Extra help (best projects, later who-to-message and an answer bank) sits below the three main panels, collapsed, and must never add steps to the core flow.
- Never make the user type what's already in the pasted text; extracted fields are editable but never a required form.

## Brand Commitments

- Name: **Offerloop**.
- Voice: calm, plain and encouraging. No guilt messages, no "you failed" states, no countdown pressure, no buzzwords. Rejections are logged quietly; an interview deserves a real celebration.
- Dark mode by default with an optional light mode, never flashing white on load. One accent colour. The look is "Studio grey" (chosen 2026-12-16): warm stone greys, off-white text, and one signal orange used only for things you can act on; data and status never borrow the orange. Headings in Inter Tight, body in Lato. The user rejected a cool grey with a teal accent as generic. The game elements (Phase 3) are small, polished details, not the whole look.
- The exported CV PDF has its own fixed look (A4, Lato, navy #1F3A5F headings with a thin rule), matching the owner's existing CV.

## Evidence on Hand

- The owner's real CV facts live in `private/` and must never appear in screenshots, tests or the demo. Screenshots use the fictional person in `backend/tests/fixtures/fictional_cv.json`.
- No testimonials, user numbers or results exist; don't invent any.

## Product Principles

1. **Fewer steps beats more features.** Anything that adds a step to paste → PDF → applied moves elsewhere or is cut.
2. **Trust is shown, not claimed.** Show the source facts, the score breakdown, the reason a line is blocked.
3. **The user decides.** Claude proposes; every change can be accepted, rejected or edited; overrides are allowed and recorded.
4. **Protect the subscription.** Claude is called only on a click, one call at a time, within a daily limit.

## Accessibility & Inclusion

- WCAG AA contrast in both themes; keyboard-friendly throughout (paste, analyse, review lines, download without a mouse); visible focus; respects reduced motion.
- Desktop first; usable on a phone-sized screen for the demo.

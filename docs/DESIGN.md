# Design principles

How Offerloop looks and reads. Read this before changing anything on screen. The product rules are in
`PRODUCT.md`; the numbers are in `frontend/src/theme/tokens.css`, which wins if the two disagree.

## The look: paper and ink

A warm charcoal page with warm off-white text, like ink on paper. Light mode is a warm off-white page.
Dark is the default and the page never flashes white on load (`index.html` paints the right colour first).

- **One accent, ink blue, only for things you can act on** (links, focus, the current item, filled buttons).
  Scores, status and data never borrow it. Status uses green, amber and red, softened with the `-tint` colours.
- **Fonts.** Geist for text, Geist Mono for small numbers, Newsreader (a serif) for page titles and the big
  numbers only (`h1`, `.stat-number`, `.score-big`, the score). Don't put the serif on buttons, labels or body text.
- **The CV is a paper page**, white with dark ink in either theme, in Lato, because that is what gets sent.
  Its sizes match the PDF and stay apart from the app's type scale.
- **Tokens only.** Colours, sizes, radii and spacing come from `tokens.css`. No raw colours or pixel sizes in
  components. Need something new? Add a token first.
- **Seven text sizes, four radii** (6, 10, 16 and the pill). One content column, so the page doesn't jump sideways
  when you change screen. Text colours stay at 4.5:1 contrast or better in both themes.
- **Motion is short** (`--transition`, 150 ms) and switches off under the OS "reduce motion" setting.
- Built for a desktop window. A phone layout is not a goal.

## What to avoid

The first look (cool grey with a teal accent) was dropped because it looked like every other AI-made app. So:

- No gradients (there are none in the app), no glow, and no rainbow of accent colours.
- No cool greys. Neutrals are warm, and the page is never pure black.
- No decorative icons or emoji. The few marks in use (the tick, the cross, the theme switch) each save a word.
- No stock marketing layout (hero, three feature tiles, big call to action). This is a work tool.

## Calm copy

- Plain, short, encouraging. Say what happened and what to do next, once.
- No guilt, no countdowns, no "you failed", no red alarm for something that is only a gap. A rejection is logged
  quietly. An interview gets a real celebration.
- No buzzwords or stock AI words ("seamless", "leverage", "supercharge"). Use the words in `PRODUCT.md`: verdict,
  match score, chance of contact (always "Estimate", never a percentage), fact, blocked line, override.
- Claude's gaps are shown as gaps, never softened into a claim on the CV.

## Less text

Every screen has to earn its words.

1. **Say each thing once.** If a heading, a hint and a button all say the same thing, keep one.
2. **A label or tooltip beats a sentence.** Explain a term in a tooltip, not a paragraph under it.
3. **Extra help is collapsed** and never adds a step to paste, analyse, download, mark applied.
4. **Empty states are one short line** and the button that fixes them.
5. **Don't ask for what is already in the pasted text.** Extracted fields are editable, never a required form.
6. Cut first, then add. A new line of text must replace an old one or show it was needed.

## Measure it

Words and buttons per screen are numbers, not a feeling:

```
backend\.venv\Scripts\python -X utf8 scripts\design\text_audit.py <port>             # words and buttons per screen
backend\.venv\Scripts\python -X utf8 scripts\design\style_audit.py <port>            # sizes, radii, contrast
backend\.venv\Scripts\python -X utf8 scripts\design\design_tour.py <out folder> <port>   # 22 screenshots, both themes
```

Run them against the **demo server** (invented person, see `private/tasks/README.md`), never the real app.
For a "less text" change, run `text_audit.py` before and after and put both numbers in the commit message.
Then open the screenshots in dark and light and look at them. Passing audits don't mean it looks right.

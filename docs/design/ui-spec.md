# UI spec: Andaaz Se

Short and binding for every page in `web/`. The approved look is `docs/design/learner-view-mockup.html.html`. CLAUDE.md section 5 applies to every screen. `scripts/check_ui.py` enforces the banned list.

## 1. Tokens (`web/styles/tokens.css`)

Taken from the mockup. Two accents changed, and one colour added, to meet two rules: at most 75% HSL saturation, and WCAG AA text contrast. The mockup's `#c2571a` is 76% saturated and only 4.0:1 on the page background. Its dark `#f08a4b` is 85% saturated.

| Token | Light | Dark | Use |
| --- | --- | --- | --- |
| `--bg` | `#f4f2ee` | `#141312` | page |
| `--card` | `#ffffff` | `#1e1c1a` | app column, cards |
| `--ink` | `#1f1d1a` | `#f1ede6` | text |
| `--muted` | `#6b665e` | `#a59f95` | secondary text |
| `--line` | `#e4dfd6` | `#34312d` | borders, rules |
| `--accent` | `#ae501b` (terracotta) | `#e4935f` | phase names, current step, main buttons |
| `--accent-soft` | `#fbeee4` | `#3a2618` | current step fill |
| `--on-accent` | `#ffffff` | `#1f1d1a` | text on an accent button |
| `--good` | `#2f7a3b` | `#7cc487` | done states, cook's tips |
| `--good-soft` | `#e6f2e6` | `#1d2e20` | their fill |
| `--approx` | `#3d6466` | `#8fb8b8` | every gram range and approximate size (rule 6: a different colour) |
| `--warn` | `#a3361f` | `#e9967f` | sensitive lines, errors |
| `--video` | `#22201d` | `#0b0a09` | the loop area |
| `--video-ink` | `#ece6dc` | `#ece6dc` | text on the loop area |
| `--video-muted` | `#b9b1a5` | `#b9b1a5` | secondary text there |

Radii: `--r-sm 10px`, `--r-md 12px`, `--r-lg 14px`, `--r-xl 28px`, `--r-pill 999px`.
Spacing: `--s1 4px`, `--s2 8px`, `--s3 12px`, `--s4 16px`, `--s5 20px`, `--s6 24px`, `--s8 32px`, `--s10 40px`.
Type scale (px): `--t-xs 12`, `--t-sm 13`, `--t-md 15`, `--t-lg 18`, `--t-xl 22`, `--t-2xl 28`, `--t-3xl 36`. Body is 15 on the card (mockup 14, raised for a 360 px phone held at arm's length in a kitchen), 18 in cook mode.
Width: app pages 440 px at most, as in the mockup; the home page may use 960 px for its lower sections.
Motion: only the loop video moves by itself. Under `prefers-reduced-motion` the loop does not autoplay (a Play button shows), and smooth scrolling is off.

## 2. Typography

- Body: `system-ui, -apple-system, "Segoe UI", Roboto, "Noto Sans", sans-serif`.
- Her Hindi words (`lang="hi"`, class `hi`): `"Noto Sans Devanagari", "Nirmala UI", "Mangal", system-ui, sans-serif`. Android ships Noto Sans Devanagari.
- Display (the recipe title and the home page name only): `"Noto Serif", "Iowan Old Style", "Palatino Linotype", Georgia, serif`. One display face, never more.
- No web fonts are fetched. `web/fonts/` stays empty: an open font may be added there later (self-hosted, never a CDN). The system faces above need no download.
- Numbers in timers use `font-variant-numeric: tabular-nums`.

## 3. Banned (checked by `scripts/check_ui.py`)

- Neon or highly saturated colours: every colour is a token listed above, at most 75% saturation. No colour literal outside `tokens.css` except `transparent`, `currentColor` and `inherit`.
- Glassmorphism: no `backdrop-filter`, no blur, no frosted or translucent cards.
- Decorative gradients, glow, heavy drop shadows, floating blobs. No `*-gradient(`.
- Purple-to-blue "AI" palettes, sparkle icons.
- Emoji as icons: small inline SVG or words instead. No emoji character anywhere in `web/`.
- Stock photos. Every picture is hers, or a placeholder drawn locally and labelled.
- Generic marketing copy ("revolutionize", "seamless", "powered by AI").
- Centred walls of identical cards. Text is left-aligned.
- Em dashes (CLAUDE.md section 8).

Accessibility: real `<button>`s, a label on every control, AA contrast in both themes (tested), a visible `:focus-visible` ring, everything usable at 360 px wide.

## 4. Recipe JSON shape

The page reads the published card, `out/{id}/recipe.json` (`backend/andaaz/published.py`, version 1, checked by `checker/card.py`). Its field names are the contract; this list only says what the page uses. Media fields are S3 keys (`clips/...`, `utensils/...`), served by the same CloudFront address as the site, so the page resolves a key against the site root (a fixture: against its own folder).

```
version, recipe_id, published_at
title            {her_words, english}
servings         {base: {low, high, unit, her_words} | null,
                  options: [{factor: "1" | "3/2" | ..., servings: int | null, unit}]}
before_you_start [{segment_id, her_words}]
phases           [{number, kind: ingredients | cooking, role, pan_words, meanwhile_with,
                   boundary_unclear, loop: key | null, line_numbers, step_numbers}]
lines            {"<number>": {number, segment_id, her_words,
                   ingredient {english, translated, her_words}, prep {english[], her_words},
                   amount {english, her_words, with_fill, grams {text, low, high, source} | null, hint},
                   utensil {her_name, unit, photo: key | null} | null,
                   sensitive {reason, note, her_answer} | null, her_clip: key | null,
                   only_if, optional, unconfirmed,
                   scaled {"<factor>": {english, her_words, less_than_one, grams | null, note}}}}
steps            [{number, phase, meanwhile, pan_unsure, text, text_by, amounts_in_text,
                   segment_ids, her_words[], line_numbers,
                   cues [{segment_id, sense, her_words, target, target_family,
                          seconds_in_her_recording | null, evidence, card_words,
                          start_frame, visit_frames[], done_frame, watch_clip}]}]
waiting, not_understood [{segment_id, her_words, ...}], missing_parts [int]
cooks_tips       [{kind, about, step_number, her_words}]
unconfirmed      [{key, kind, segment_id, about}]
```

**Added by SUI, optional** (the page works without them; `published.py` does not write them yet, S16 adds them):

```
media            {type: "video" | "audio", edited: bool}   absent: "video" if any loop or clip exists
recorded_seconds int                                        the length of her recording
steps[].title    string | null                              short, from code tables (verb + ingredient); absent: "Step n"
cues[].glossary  string | null                              a general tip from a fixed table, labelled "General tip, not her words"
lines[].amount.unit_kind  pinch | handful | drop | count | measure | ...   for the page's whole-number guard
```

**Not in the shape, on purpose:** the URL of her whole original. `raw/` is private and expires after 7 days (CLAUDE.md section 3), so "Watch how she did it" plays the cue's `watch_clip`, her kept clip with sound from a few seconds before the done moment.

## 5. Display rules (`web/recipe/rules.js`, tested)

- Grams only from the JSON, as "about low to high g", in `--approx`. Never computed in the browser. Hidden when null.
- Servings: "for N people" only when `servings.base` exists; otherwise "1×", "2×".
- Scaling reads `scaled[factor]`. A sensitive line at another scale shows her amount, "her amount for her base", and "add a little, taste first". A pinch, handful or drop with a fraction falls back to her words. `less_than_one` shows "less than" her amount.
- Durations: "about mm:ss in her recording", then "flame and quantity change it, so watch for the cue". Hidden when null or when `media.edited`.
- Every picture carries `card_words` ("Her pan", "Her pan, added later", "Example, not her pan", "No picture").
- Cook's tips in their own style, labelled "Cook's tip, her answer". A glossary line labelled "General tip, not her words".
- Unconfirmed lines say "unconfirmed" and keep her words.
- At a scale other than 1×, a step with `amounts_in_text` says "Amounts in this sentence are for her 1×".

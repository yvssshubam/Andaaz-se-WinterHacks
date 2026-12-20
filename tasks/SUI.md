# SUI · Design system, recipe card, home page · Sonnet · medium

**Objective:** one design system for every page, the learner's recipe card (video and audio recipes, cook mode) and a home page whose main action is uploading. Run outside the roadmap order; it does not replace S09 or S16, which wire data into these pages.
**Depends on:** S09 (upload flow), S13 and S16 backend (the published card data).
**Read first:** `docs/design/learner-view-mockup.html.html` (the approved look), CLAUDE.md section 5, `backend/andaaz/published.py` (the card data), `web/js/app.js` (the upload flow).

**Tasks**
- [x] Step 1: this file, the `TASK.md` row, a line in `tasks/S09.md` and `tasks/S16.md`, `docs/design/ui-spec.md` (tokens, type, banned list, recipe JSON shape), CLAUDE.md section 11.
- [x] Step 2: `web/styles/tokens.css` (light and dark) and `web/styles/base.css`: mobile first, 440 px app width, reduced motion respected.
- [x] Step 3: `web/recipe/`: reads the published card (`?id=`, or a fixture), video mode (sticky phase loop and tabs, her pictures with evidence words, "Watch how she did it" with "Back to loop", cook mode) and audio mode (no video area, "Done when" in her words, "No picture", cook mode). Fixtures `web/fixtures/recipe-video.json` and `recipe-audio.json` (dal tadka), placeholder clips and frames made locally with ffmpeg.
- [x] Step 3 rules: her-words toggle on every step and ingredient; grams only from the JSON, "about low to high g", approximate style; servings relative unless a base was stated; pinch, handful and sensitive lines never fractional; timers "about mm:ss in her recording" and hidden when null; evidence label on every picture; cook's tips and general tips labelled apart; "unconfirmed" kept; "Before you start".
- [x] Step 4: `web/index.html` home page: name, one line, the upload area as main action (file, all at once or in parts, two questions, progress), wired to the real S09 flow (edit token, kitchen-set gate kept), "Upload is not connected yet" when the build has no API address; record stays visible; three how-it-works steps; a real card preview from `recipe-video.json`.
- [x] Checks: `scripts/check_ui.py` (blur, backdrop-filter, gradients, emoji, em dash, colour tokens over 75% saturation, from a listed set) and a pytest that runs it; tests for the display rules (`web/recipe/rules.js`, node tests run by pytest); a contrast test of the tokens.
- [x] Screenshots at 390 px with headless Chrome: home, recipe-video top and a cue step, recipe-audio, cook mode, in `docs/design/screens/`, looked at before finishing.

**Outputs:** `docs/design/ui-spec.md`, `web/styles/`, `web/recipe/`, `web/fixtures/`, the new `web/index.html`, `scripts/check_ui.py`, tests.
**Done when:** every page passes `check_ui.py`, the display-rule tests pass, `tests/unit` passes, and the four screenshots were looked at. No deploy and nothing uploaded to S3.

**Progress notes** (filled in by the session before stopping)
- Last worked on: 2026-12-20, Opus 5.5 (the row asks for Sonnet, medium).
- Status: done. Details, decisions and the backend fixes: `docs/reference.md`, "SUI".
- Verified by: `.venv/Scripts/python.exe -m pytest tests/unit -o addopts="" -q` (see PROJECT_CONTEXT "Test results"), which runs `scripts/check_ui.py` (clean) and every node test in `tests/web/` (150, of them 15 new in `recipe.test.mjs`). `ruff`: clean. Screenshots looked at, light and dark: `docs/design/screens/` (home, home-full, recipe-video-top, recipe-video-cue, recipe-video-scaled, recipe-video-watch, cook-mode-video, recipe-audio, recipe-audio-cue, cook-mode-audio).
- Left to do (for S16 and S09, which wire data only): `published.py` writes the SUI fields (open issue 62); a live publish opened on the recipe page; a phone run of the home page upload against the deployed API; the sharing link (S16).
- Deviations, all recorded in the reference: the recipe JSON is the published card; "Watch" plays the kept `watch_clip`; two accent colours changed for the 75% and AA rules; no self-hosted font; no `web/record/` page (recording is in the S09 flow, offered on the home page); no commit (CLAUDE.md section 10).
- Blockers: none.

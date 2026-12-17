# PROJECT_CONTEXT.md: current state of Andaaz Se

Updated at the end of every session. A fresh session reads this after `CLAUDE.md` and before `TASK.md`, and continues from "Exact next step".

**Last updated:** S03 (done), 2026-12-17
**Current phase:** S01 deployed to Sydney (stack `andaaz-se`); contracts, number parser, segmenter and checker built (local code only, not deployed)

## Status at a glance

| Done | Partial | Next up |
| --- | --- | --- |
| S00, S02, S03 | S01 (Bedrock check only) | S04 |

**Partial session details:** S01 is deployed and curl-tested. Left only the P2 Bedrock check (blocked until AWS verifies the account). Stack outputs (not secret): ApiUrl `https://wg72uyy74qtwpb3wghtrs4iave0figzy.lambda-url.ap-southeast-2.on.aws/`, SiteUrl `https://rrkrq2itl5pghb35ii2wvvzzw40vnfpg.lambda-url.ap-southeast-2.on.aws/`, media bucket `andaaz-se-mediabucket-g9uteonxfbaw`, table `andaaz-se-Table-LMCMG65O2J1S`. Deploy with `sam deploy --no-execute-changeset --parameter-overrides AlertEmail=<email> SiteOrigin=<site url without trailing slash>`, show the change set, then `aws cloudformation execute-change-set`.

## Deferred features

Features postponed during the build. Never deleted: each stays listed until it is built.

None yet.

## Exact next step

Start S04 (part pipeline, **Sonnet, medium**) from `tasks/S04.md`. The segmenter logic exists (`segmenter.py`, `transcript.py`): wire it into a Lambda. S04 creates AWS resources, so show every command to the user first. If AWS work has to wait, S05 (Opus, medium) needs no AWS. S01 only waits on the Bedrock P2 check.

## Session log

| Session | Date | Model | Result | Notes |
| --- | --- | --- | --- | --- |
| S03 | 2026-12-17 | Opus | done | Checker, retry contract, join diff, line checks, 74 planted errors |
| S02 | 2026-12-17 | Opus | done | Contracts, label schema, number parser, segmenter, ratios |
| S00 | 2026-12-16 | Opus | done | Repo started; `CLAUDE.md`, `TASK.md`, `tasks/` and this file written; design docs copied to `docs/design/`. `TASK.md` split into an index plus one file per session to save tokens |

## What exists

S00 made the planning files, `.claude/` settings and hooks, and `docs/design/` (layout in `CLAUDE.md` section 7).

S01 additions:

| Path | What it is |
| --- | --- |
| `backend/andaaz/store.py` | Zero-padded key builders, `raw_part_key` |
| `backend/andaaz/auth.py` | Edit token: `new_token`, `hash_token` (SHA-256), `token_matches` (constant time) |
| `backend/functions/api/app.py` | `POST /recipes`, `POST /recipes/{id}/parts`; class `Api` takes table, s3, settings, clock |
| `template.yaml`, `samconfig.toml` (gitignored) | Buckets, CloudFront with OAC, table 5/5 plus `gsi1` 2/2, api function URL, budgets |
| `tests/unit/` | 26 tests using moto (no live AWS) |
| `.env.example`, `.gitignore` | Secrets hygiene, no AWS keys anywhere |

S02 additions (all in `backend/andaaz/` unless noted):

| Path | What it is |
| --- | --- |
| `contracts.py` | Every data shape, field names below. `to_plain` / `from_plain` for JSON |
| `text.py` | `match_key(word)`: comparing words across nukta, vowel-sign, nasal and Latin spellings. Never shown or stored |
| `rules/number_words.py` | Word tables: numbers, units, "do" as a verb, idioms, particles |
| `numbers.py` | `read_amounts(words)` gives one `AmountReading` per number phrase; `amount_at(words, positions)` reads what the labeller pointed to; `variable_letter(unit)` |
| `transcript.py` | `words_from_transcribe(json)`, `low_confidence_words(words, 0.5)` |
| `segmenter.py` | `segment_words(words, part_number, pause_s=0.15)` |
| `ratios.py` | `ratio_within_vessel(line, line)`: exact ratio or None |
| `backend/schemas/labels.schema.json` | Labeller output. A test keeps it equal to `Label` in `contracts.py` |

**Contract field names**
- All word positions are **1-based inside the segment**. Amounts are `Fraction`, saved as text ("7/4").
- `Word`: text, start, end, confidence. `Segment`: part_number, number, first_word, words; properties segment_id ("S4"), full_id ("P1S4"), last_word, start, end, text; `words_at(positions)`.
- `AmountReading`: status, positions, low, high, unit, unit_kind, unit_size, fill, pack_size, reason, suggested, suggested_words. Status is parsed, suspect (likely misheard), unparsed (not certain) or not_amount (grammar). **Only parsed can hold a value**; the class refuses anything else.
- unit_kind: vessel, pinch, handful, real, packet, count, length, people, time, event, temperature, not_stated. `is_ingredient_amount` leaves out people, time, event and temperature.
- `Label`: segment_id, type, cue_sense, time_tag, time_tag_words, vessel_event, vessel, vessel_words, linked_segment, cue_words, texture_family, action_words, items, unsure. `LabelItem`: ingredient_words, amount_words.
- `Line`: line_number, segment_id, type, her_words, start, end, ingredient, ingredient_words, amount_text, amount, variable, time_tag, cue_sense, vessel_event, vessel, phase, flags.
- `Vessel`: letter, her_words, role, contents, deciding_signals. `UtensilSize`: state, low, high, measure, source, shape, shape_error. `Question`: question_number, kind, segment_id, text, choices, prefilled, blocking, clip_number, answer, skipped. `Clip`: clip_number, kind, part_number, start, end, phase, chosen_frame.

S03 additions, `backend/andaaz/checker/`:

| Path | What it is |
| --- | --- |
| `__init__.py` | What to import: `label_and_check`, `check_part`, `check_recipe`, `join_only_added_links`, `CheckSettings`, `LabelledPart`, `Level` |
| `retry.py` | `label_and_check(segments, ask_labeller, settings)`: labels one part, retries once with the exact errors, holds back what still fails as `not_understood`. `ask_labeller(error_text or None)` returns the answer as a dict, so any labeller fits |
| `report.py` | `check_part` (before the join), `check_recipe(parts, lines, held_back, settings)` (after it). A `Report` has failures, questions, notes, not_checked |
| `view.py` | `Issue`, `CheckSettings` (low_confidence, aliases, careful_segments), `RecipeView` (lookups the rules use) |
| `invented.py`, `dropped.py`, `heard.py`, `lines.py`, `join_diff.py` | The rules, by area |
| `extensions.py` | Rule areas not built yet. They raise, and every report lists them in `not_checked` |
| `tests/eval/planted_errors/*.json` | 74 planted cases, run by `tests/unit/test_planted_errors.py` |
| `tests/fixtures/labels_part01.json`, `labels_two_parts.json` | Hand-written clean labels |

Levels: `failed` (retry once, then held back), `question` (only the cook can settle it), `note` (stored, never asked).

## User prerequisites status

| Item | Status | Result |
| --- | --- | --- |
| P1 AWS account, CLI, SAM CLI, and `python3` with `pytest` on your machine (the hooks use them) | not done | |
| P2 In-Region Nova Micro and Nova Lite calls in Sydney, plus Sydney prices (do now) | not done | |
| P3 Lambda concurrency limit in Sydney (do now) | done 2026-12-17 | Limit is 10 (all unreserved). Reserved concurrency is impossible, so the template has none. An increase request would be needed for more than 10 parallel Lambdas |
| P4 Manual `hi-IN` Transcribe batch job in Sydney (do now) | done 2026-12-17 | `local/preflight.wav` (TTS, 41.6 s, 44.1 kHz mono wav): job completed in about 45 s, 105 words, mean word confidence 0.853, no custom vocabulary. Output saved as `tests/fixtures/transcribe_part01.json` (account id redacted). Cost about $0.004. Output uses Devanagari digits as numerals ("35 कटोरी" for a spoken amount, probably "saade teen"), a real misheard-amount case for S08 |
| P5 10-minute Chrome recording, screen on | not done | |
| P6 Palm-ratio photos | not done | |
| P7 AR phone tests (gates S17) | not done | |
| P8 Real recipe clips and demo recipe | not done | |

## Decisions already fixed (from the corrected design docs)

These are settled. Do not reopen them without the user.

- Budget: $200 in credits on a Paid plan, with a $20 monthly spend limit that pauses the project. Working ceiling $10 a month. Transcribe batch at about $0.006 a minute is the main cost. A 10-minute recipe costs about $0.07 to $0.08, and a 40-minute one about $0.30 to $0.35 (estimates; measure on the first real run).
- Region `ap-southeast-2` (Sydney), changed from Mumbai by the user on 2026-12-17. Nova Micro and Nova Lite are available in-Region in Sydney; Transcribe batch supports `hi-IN` there. Recordings are therefore stored in Australia, not India. Uploads from India travel further, so expect slower part uploads (multipart upload with retries handles a weak connection). Prices in the docs are US East figures; Sydney prices may differ, so measure the real cost on the first run.
- Uploads go S3 → EventBridge → Step Functions.
- One labeller call per part, plus one join call after Finish. The join pass only adds links.
- Finish race guard: a conditional update from `recording` to `processing`, attempted by both the API and the last part's pipeline.
- Answers at review start a short agent run; data changes only, nothing is re-cut.
- `LINE#` items hold the labeller's segment types. All numeric sort keys are zero-padded.
- A 60-minute cap on both recordings and uploads.
- Reserved concurrency only if the account limit is well above 100 (Lambda keeps 100 unreserved).
- The Nova Micro price ($0.035 in, $0.14 out per million tokens) is **unverified**: the linked source was for a different model. Check the Bedrock pricing page in S06.
- No size or range ever comes from a typical hand. A typical palm (about 7 to 9 cm) may only pre-fill the last-option question, marked as a guess.
- Fill unknown: level to heaped for solids and powders only.
- Servings scale only from a stated base; otherwise relative only.
- "Thodi der" and the other time phrases are never flagged as misheard amounts.
- AR is built last, on day 3, with a half-day cap. If it fails, the fallback is photo setup plus her hand in the video plus one answer.

## Key numbers (so sessions need not reopen the docs)

| Item | Value |
| --- | --- |
| Recording part | About 10 minutes; cue at about 9; soft cap about 12 |
| Upload split | 5 to 10 minute pieces at pauses, a few seconds of overlap |
| Phase loop | 4 to 8 s, muted. Cue clip 3 s with sound. "Aise" clip 2 s |
| Frame candidates | 6 to 8 per cue, plus the "not yet" visit; at most 2 vision calls per cue |
| Questions | At most 6 corrections (target 3 after her third recipe); at most 3 cook's tips; about 20 agent tool calls |
| Presigned links | Expire in 15 minutes |
| Lifecycle | 7 days for `raw/ audio/ stages/ frames/` |
| DynamoDB | Table 5 RCU/5 WCU, GSI 2/2 |
| Lambda memory | 1 to 2 GB for ffmpeg and MediaPipe; one recipe at a time |
| Palm ratio | Frames from the 2 s before "katori"; skip hands turned over about 60°; 6 to 10 frames, middle value; katoris within about 15% are asked about |
| AR | Tilt band 30° to 45°; width about ±5 to 10%; volume about ±15 to 30% (estimates) |
| Labeller test bar | Most labels right, zero invented numbers |
| Budgets alerts | $5, $10, $15 actual monthly spend, plus forecast over $15 |

## Decision log (changes made during the build)

| Session | Decision | Reason |
| --- | --- | --- |
| S00 | Subagents turned off for the whole project | Claude Pro usage; user's choice |
| S00 | Sonnet is the project default model; Opus only by `/model opus` | Stops routine work running on Opus by accident |
| S00 | Costly and destructive AWS commands always ask first, even in auto mode | Protects the budget and the $20 monthly pause limit; CLAUDE.md alone is not enforced |
| S00 | New AWS setup: $200 credits, Paid plan, $20 monthly limit that pauses the project; no cross-Region features for any service; the pre-17-December checks run now as S01 pre-flight | Given by the project's AWS setup |
| S00 | Region changed from `ap-south-1` (Mumbai) to `ap-southeast-2` (Sydney); design docs overridden through `CLAUDE.md` | User's choice. Both Transcribe `hi-IN` batch and in-Region Nova Micro and Nova Lite are available in Sydney |
| S00 | Claude never pushes to GitHub; only the user pushes. Enforced by deny rules for `git push` and `gh` create/merge/release commands | User's rule |
| S00 | CLAUDE.md is trimmed in S06, S12 and S18 as code replaces its descriptions; PROJECT_CONTEXT.md is condensed at 15 KB | CLAUDE.md is sent with every message of every session, so text the code already shows is wasted usage |

| S01 | No Lambda layer yet: the api function uses `CodeUri: backend/` so `andaaz` is importable | Simpler; add a layer when several functions need it. Tell the user |
| S01 | Token in header `x-edit-token`. Minutes tracked as seconds. Part number from an atomic counter on META, which also re-checks token, status and the 60 minute cap. Daily per-cook limit (default 120 min) in item `COOK#id / USAGE#date`. cook_id is client-supplied (no sign-in), so the daily limit is soft | Atomic writes avoid races |
| S01 | Media bucket CORS origin is parameter `MediaCorsOrigin` (default `*`); tighten to the CloudFront URL after first deploy | CloudFront and bucket CORS would form a dependency cycle |
| S01 | No reserved concurrency | P3 not checked |
| S01 | Multipart `complete` and abort endpoints not built; S09 | |

| S01 | Keep Map state `MaxConcurrency` at 2 to 3 (account limit is 10). No concurrency increase request yet | User's choice |
| S01 | **CloudFront refused** (account must be verified; support case open). Using the CLAUDE.md fallback: site served by Lambda `SiteFunction` (function URL, reads the private site bucket, serves `/config.json` with the API URL); media through presigned S3 links; no CloudFront or OAC. Both buckets private, no public policies. Template parameter `MediaCorsOrigin` is now `SiteOrigin` (API CORS and media bucket CORS) | Account verification. Add CloudFront back once verified. Media read links (GET presign) are not built yet: needed by S13/S16 |
| S01 | Bedrock also blocked until verification. Stay stubbed behind interfaces; add a rule-based labeller as a fallback (S05) | User's decision |
| S02 | A segment has one label, but a label has a list of `items`, so "jeera aur haldi daalo" keeps both ingredients. Each item becomes its own `LINE#` | One label per segment is a checker rule |
| S02 | Segments cut at pauses of 0.15 s or more, plus before an amount or a correction that directly follows a finished amount. Punctuation is ignored. Under 0.6 s, a pause never splits a number from its unit | In the fixture the gap before "do teen hari mirch" is 0.05 s, so no pause threshold can find it. 0.15 was chosen on one TTS clip: check it on P8 recordings |
| S02 | A two-digit number ending in 5 before a household unit (cup included) is suspect, with no value. 35 suggests saadhe teen, 25 dhai, 15 dedh. "Der" before a household unit is suspect too | User's rule. Transcribe loses the decimal point of 3.5 |
| S02 | "Aadhi katori" is the value 1/2 with fill unknown. Fill `half` is only for "do aadhi bhari katori" | Otherwise the half would count twice in grams |
| S02 | "Do" after a verb and before a unit ("daal do chammach") is unparsed; "do paav" is unparsed (weight or bread); glass and ladle get variables G and L | Never guess |
| S02 | `jsonschema` added to `requirements.txt` (tests) | Validates the label schema |
| S03 | Low confidence alone is a note. It is a question only on a correction or a segment in `careful_segments`. Threshold is `CheckSettings.low_confidence`, default 0.5 | User's rule |
| S03 | A suggestion ("saadhe teen" for 35) only pre-fills a question. A line holding 3.5 for it fails the check | User's rule |
| S03 | The retry answer replaces the first only if it fails on no more segments | A worse second answer should not lose good lines |
| S03 | A correction that names no ingredient must replace the last amount before it | Stops a salt correction landing on rice |
| S03 | A clip starts up to 3 s before its sentence, at the end of the one before | "35" has almost no time of its own in Transcribe |
| S03 | `from_plain` never converts types ("false" is refused) | Nova does not enforce the schema |

Add rows like: `S06 | Kept Nova Micro | 26/28 labels right, 0 invented numbers`.

## Open issues and questions for the user

1. **The "15 value-integrity requirements"** do not appear as a numbered list in either uploaded design doc. An earlier draft of the measuring doc had a numbered checklist that was dropped when the docs were reverted to "required fixes only". `CLAUDE.md` section 5 compiles the 17 integrity rules the current docs do state. If a separate list of 15 exists, paste it and reconcile it with section 5.
2. **"(A)" in the measuring doc** most likely means "Assumption" (the doc ends with "'Assumption' and 'estimate' mark anything not yet backed"). Treat it that way unless the user says otherwise.
3. **Fill heaped ≈ 2× level** is an assumption to verify with the builder's weighing tests (S18).
4. **The 15% threshold** for telling katoris apart is a guess, set from the P6 photos and the S15 harness.

5. **Nova Micro does not support Bedrock structured outputs** (AWS model card, checked 2026-12-17). It does support tool calling. S05 and S06 should pass `labels.schema.json` as the input schema of a tool, then validate the answer in code before using it. The design doc and `CLAUDE.md` assume structured output. Nova Lite not checked.
6. **Implausible amounts that are still read as said** (for the S08 sense check): "23 chammach" (maybe "do teen") and "125 katori" (maybe sawa). Only the ending-in-5 rule exists now.
7. **Digit words get almost no time in Transcribe** ("35" lasts 0.02 s in the fixture, after a 1.1 s gap that holds the real speech). Clips for a digit word must start before that gap (S08, S13).
8. **The Hindi word tables need a native check**: `rules/number_words.py`.

9. **What the checker cannot catch:** a label that is plausible but wrong, such as a wrong time tag or a real food word from another meaning. S07 adds time tag and pan rules; the rest depends on the labeller eval (S05, S06).

## Test results

- S03: `.venv/Scripts/python.exe -m pytest -q`: 484 passed, 5 xfailed (rule areas for S07, S08, S13). 74 of 74 planted errors caught. No AWS calls made.

- S02: `.venv/Scripts/python.exe -m pytest -q`: 372 passed, 0 failed. No AWS calls made.
- Fixture words under 0.5 confidence (position, word, score): 5 बनाएंगे 0.107, 11 रातभर 0.384, 32 भुनो 0.346, 56 पौने 0.296, 57 दो 0.348, 62 "35" 0.268, 71 डेढ़ 0.01, 74 तीन 0.401, 79 थोड़ी 0.058, 83 सीटी 0.324, 100 प्याज 0.324.

- S01: `.venv/Scripts/python.exe -m pytest -q`: 37 passed, 0 failed. `sam validate --lint`: valid. `sam build`: ok. Live curl test against the deployed API: create recipe 201; write with no token 403; wrong token 403; right token 201. SiteFunction `/config.json` 200. Roles checked: SiteFunction reads the site bucket only; ApiFunction has DynamoDB Get/Put/Update on the table and S3 Put/Abort on `raw/*` only.

## Pending work

S01 remainder (Bedrock check) and S04 to S18 (`tasks/`), and prerequisites P1 to P8 (`TASK.md`).

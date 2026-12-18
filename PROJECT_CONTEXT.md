# PROJECT_CONTEXT.md: current state of Andaaz Se

Updated at the end of every session. A fresh session reads this after `CLAUDE.md` and before `TASK.md`, and continues from "Exact next step".

**Last updated:** S05 (partial, stopped by the user), 2026-12-18
**Current phase:** Part pipeline deployed and run live in Sydney (stack `andaaz-se`). The pipeline still uses the stub labeller. A rule-based labeller is written and run by hand on the fixture, but it has no tests yet and is not wired in

## Status at a glance

| Done | Partial | Next up |
| --- | --- | --- |
| S00, S02, S03, S04 | S01 (Bedrock check only), S05 (rule-based labeller only, untested) | finish S05 |

## S05 so far (2026-12-18, Opus, high effort)

The user scoped this session to the rule-based labeller only, with no AWS, sam or git commands. Claude did not commit.

**Finished (code only; checked by hand runs, no unit tests yet)**
- `backend/andaaz/labeller_rules.py`: `label_segments(segments, error_text=None)` has the same signature and answer shape as the stub (`labeller: "rules"`, `labeller_status: "rules"`, `labels`), plus an `unplaced` list (segment id and reason) for debugging. Each word is sorted into a class (amount from the S02 parser, verb by stem and ending, cookware, function word, content...), then rules are tried in order: correction, not about the recipe (servings, "aaj ... banayenge", greetings), cue ("... hone tak", "jab tak ... na", "jab ... lage", "N seeti"), texture target ("... lagna/hona/dikhna chahiye", "... jaisa", "aisa ho jaana chahiye"), recap ("toh humne daala") and the ingredient lines after it, verb lines (add, prep, cook, take, done), and lines with no verb. **Unsure means no label**: the checker then puts the segment on "We didn't understand". It refuses lines with a negation, a hedge ("shayad"), "itna/utna", "aise" outside a texture target, a container or tool amount, two pans, a non-pan place ("tel mein"), or several actions.
- `backend/andaaz/rules/labeller_words.py`: the word tables (verb stems by kind, endings, helper verbs, time words, cue senses, texture families, refusal words). **Needs a native Hindi check.**
- Fixture result (`tests/fixtures/transcribe_part01.json`, 26 segments): 26 labelled, 0 unplaced. `check_part` on the raw answer: **0 failures, so 0 invented values**. Questions: the suspect "35 कटोरी" (S13) and a low-confidence correction (S15), both correct. Compared with the hand labels (`tests/fixtures/labels_part01.json`): 12 of 26 identical. The other 14 differ only in ways chosen on purpose: no pan letter for "इसमें" or an unnamed pan (12 segments, S07 decides pans); S14 "नमक दो चम्मच" has no verb, so time tag and add are left `none`; the S15 correction has time tag `none`.
- Probed by hand with about 45 made-up sentences (Hindi and Latin). Unsure lines were left unplaced as intended. Six bugs found, listed below.

**The six bugs found**
1. FIXED: a promise ("बाद में धनिया डालेंगे") was labelled `vessel_event: add`; it is now `none`, because nothing is added yet.
2. FIXED: "रातभर" and "रात" were not function words, so "चावल रातभर" would have been one ingredient name.
3. FIXED: "आने दो" was not read as a verb, so "तीन सीटी आने दो" lost its action words.
4. NOT FIXED: "अभी" is not a function word, so "अभी जीरा डालेंगे" gives the ingredient "अभी जीरा" (words 1 and 2). This is a wrong ingredient name, and the checker does not catch it. Fix first: add अभी/abhi (and the other NOW and time words) to `FUNCTION_WORDS`.
5. NOT FIXED: the Latin ending "yenge" is missing, so "aaj hum dal makhani banayenge" is not read as the intro and is left unplaced (reason `unclear_verb`, because Latin "dal" is also the bare verb stem "daal").
6. NOT FIXED: a cue is linked to the nearest earlier step even when it names an ingredient that step does not have: "जब जीरा चटकने लगे" after "तेल गरम करो" links to the oil step. It should stay unlinked unless the step's items include the ingredient the cue names.

Known recall losses (safe, unplaced rather than wrong): participles before an ingredient ("पिसी चीनी", "बारीक कटा हुआ प्याज") count as a second action; "ढक के 5 मिनट पकाओ" is not joined because a time sits between the two verbs; "दाल को रात भर भिगो दो" is unplaced with the misleading reason `unit_without_number`.

**Left to do, in order**
1. Fix bugs 4, 5 and 6, and the ruff warning (`labeller_rules.py`: use `itertools.pairwise` in `_joined_by_aur`).
2. Unit tests, `tests/unit/test_labeller_rules.py`: the fixture (answer passes `labels.schema.json`, `check_part` has no failures, `label_and_check` holds nothing back, the agreement with the hand labels stays at least as above) and one test per pattern and per refusal, using the probe sentences (each bug above gets a test). Mark every Hindi test line for the user to check.
3. Wire it in: `labeller.label_segments` calls the rule-based labeller. Update `tests/unit/test_part_pipeline.py` (two stub tests assume `not_wired` and zero labels) and `test_part_state_machine.py` (`LabelStub` state name). Local only; a deploy needs the user.
4. The other S05 tasks, not started: `backend/prompts/labeller.md`, `join.md`, `second_opinion.md`; `tests/eval/labeller_sentences.yaml` (25 to 30 sentences, Hindi marked for the user); `scripts/run_labeller_eval.py` (write, do not run); then run the rule-based labeller on the eval set and record label accuracy and invented numbers.
5. End-of-session steps: `tasks/S05.md` and `TASK.md` (not updated this session), and condense this file (it is about 27 KB, over the 15 KB limit).

**Partial session details:** S01 is deployed and curl-tested. Left only the P2 Bedrock check (blocked until AWS verifies the account). Stack outputs (not secret): ApiUrl `https://wg72uyy74qtwpb3wghtrs4iave0figzy.lambda-url.ap-southeast-2.on.aws/`, SiteUrl (CloudFront) `https://d2n1h4siwsr3ab.cloudfront.net`, media bucket `andaaz-se-mediabucket-g9uteonxfbaw`, table `andaaz-se-Table-LMCMG65O2J1S`. State machine `andaaz-se-part` (output `PartStateMachineArn`). Deploy with `sam deploy --no-execute-changeset --parameter-overrides AlertEmail=<email> SiteOrigin=<site url without trailing slash>`, show the change set, then `aws cloudformation execute-change-set`.

## Deferred features

Features postponed during the build. Never deleted: each stays listed until it is built.

None yet.

## Exact next step

**Continue S05 from "Left to do, in order" in the "S05 so far" section above** (Opus, medium). It needs no AWS. Start with bug 4 (a wrong ingredient name) before anything else. Older notes follow: the pipeline calls the labeller through `andaaz/labeller.py: label_segments(segments, error_text)`; S06 swaps the stub for Bedrock or the rule-based labeller (Bedrock is still blocked). The pipeline calls the labeller through `andaaz/labeller.py: label_segments(segments, error_text)`; S06 swaps the stub for Bedrock or a rule-based labeller (Bedrock is still blocked). Rerun the live check any time with `.venv/Scripts/python.exe scripts/run_part.py local/preflight.wav --yes` (about $0.004; asks first). **User instruction for S04: Claude does not commit.** The S04 work and the CloudFront restore are uncommitted; suggested message: `S04: part pipeline to stages, CloudFront restored`. Open: the site bucket has no `index.html` (the site is built in S09 to S16); `https://d2n1h4siwsr3ab.cloudfront.net/` returns 403 until one is uploaded. Media read links (presigned GET) are no longer needed: S13 and S16 serve `clips/` through CloudFront.

## Session log

| Session | Date | Model | Result | Notes |
| --- | --- | --- | --- | --- |
| S05 | 2026-12-18 | Opus | partial | Rule-based labeller written: fixture 26 of 26 placed, 0 checker failures. 3 bugs fixed, 3 open. No tests yet, not wired, not committed |
| S04 | 2026-12-17 | Sonnet | done | Part pipeline deployed and run live (33 s, 41.6 s of audio). Presigned-link bug from S01 fixed |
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

S04 additions (deployed, live run passed):

| Path | What it is |
| --- | --- |
| `backend/statemachines/part.asl.json` | Begin, IsDuplicate, PrepareAudio, StartTranscribe, Wait 20 s, PollTranscribe, Segment, LabelStub, Check, ClipsNotBuiltYet. Any failure goes to MarkPartFailed (DynamoDB write) then Fail. Retries at most 2 |
| `backend/functions/{begin,audio,transcribe,segment,label,check}/app.py` | One Lambda per step. Each is a class with injected clients (tests use moto) plus a lazy `handler` |
| `backend/andaaz/ffmpeg.py`, `stages.py`, `partstate.py`, `labeller.py` | ffmpeg command and duration reading; read/write `stages/` JSON; one-call PART update; the stub labeller |
| `store.py` | `audio_key`, `stage_key(recipe, part, stage)`, `parse_raw_key` |
| `template.yaml` | `HindiWords` vocabulary (`andaaz-se-hindi-words`), `FfmpegLayer`, 6 functions with 7-day log groups, `PartStateMachine`, EventBridge rule on `raw/` |
| `scripts/fetch_ffmpeg.py` | Puts a static ffmpeg (from the imageio-ffmpeg wheel, 79 MB) in `layers/ffmpeg/bin/` (gitignored). Run before `sam build` on a fresh clone |
| `scripts/run_part.py` | Creates a recipe, uploads a wav through the presigned link, waits, prints segments, labels and checker report. Never prints the edit token |
| `tests/unit/test_part_pipeline.py`, `test_part_state_machine.py` | Lambdas on the real fixture with moto; static checks of the state machine and template |

Stage files per part: `stages/{recipe}/part-{nn}.{transcribe,segments,labels,checked}.json`. PART item fields: status (`uploading`, `processing`, `audio_ready`, `transcribing`, `transcribed`, `segmented`, `labelled`, `checked`, `failed`), execution_id, audio_key, audio_seconds, transcribe_job, transcribe_key, segments_key, word_count, segment_count, labels_key, labeller_status, checked_key, label_count, not_understood_count, question_count, failure, failure_detail.

Levels: `failed` (retry once, then held back), `question` (only the cook can settle it), `note` (stored, never asked).

## User prerequisites status

| Item | Status | Result |
| --- | --- | --- |
| P1 AWS account, CLI, SAM CLI, and `python3` with `pytest` on your machine (the hooks use them) | not done | |
| P2 In-Region Nova Micro and Nova Lite calls in Sydney, plus Sydney prices (do now) | not done | Bedrock blocked until AWS verifies the account. Sydney Transcribe price not yet checked on a bill |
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
| S01 | (SUPERSEDED by the next row, 2026-12-18) **CloudFront refused** (account must be verified; support case open). Using the CLAUDE.md fallback: site served by Lambda `SiteFunction` (function URL, reads the private site bucket, serves `/config.json` with the API URL); media through presigned S3 links; no CloudFront or OAC. Both buckets private, no public policies. Template parameter `MediaCorsOrigin` is now `SiteOrigin` (API CORS and media bucket CORS) | Account verification. Add CloudFront back once verified. Media read links (GET presign) are not built yet: needed by S13/S16 |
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

| S04 | Audio step writes mono 16 kHz FLAC (`audio/{recipe}/part-{nn}.flac`), not an m4a copy | A browser WebM holds Opus, which m4a cannot carry; FLAC is lossless and Transcribe's preferred input. The task text said "m4a or similar" |
| S04 | The stub labeller returns **zero labels** and says `labeller_status: not_wired`. The checker then puts every segment on the "We didn't understand" list | CLAUDE.md section 6: a stub must never return plausible fake data. It is also the honest state of an unlabelled part |
| S04 | Check Lambda writes the verdict to `stages/` and counts to PART, but no `LINE#` items | LINE items need a real labeller (S06) |
| S04 | The ffmpeg binary is copied from `/opt/bin` to `/tmp` and chmod-ed at run time | A layer zipped on Windows loses the execute bit |
| S04 | `Begin` claims a part with a conditional write on `execution_id`. A second execution for the same part ends as `DuplicateEventIgnored`; a retry of the same execution, or a part in `failed`, is let through. A raw object with no PART item is refused | S3 events can arrive twice |
| S04 | Transcribe word list (`HindiWords`, in the template): dedh, dhai, sawa, paune, paav, chutki, plus saade. The nukta letters must be the single character U+095D. A separate nukta mark U+093C is rejected | Checked live with a probe vocabulary (deleted). The vocabulary did not change the "35 कटोरी" result on the fixture |
| S04 | No Map state this session, so `MaxConcurrency` is still undecided (2 to 3 when S09 adds it) | Lambda limit is 10 |
| S04 | Fixed an S01 bug: the API signed presigned links with SigV2 on `s3.amazonaws.com`, so S3 answered 307. `build_s3_client()` now uses SigV4 and virtual addressing, giving the regional host | Found by the first real upload. Would have broken browser uploads |
| S04 | The API still has no "complete upload" route. `scripts/run_part.py` completes the multipart upload with the user's own credentials | S09 builds the route. The browser must never hold AWS keys |
| S04 | `awscrt` added to `requirements.txt` | boto3 cannot read `aws login` credentials without it (needed by `scripts/`) |
| S04 | User told Claude not to commit in S04; `git commit` is also denied in `.claude/settings.json`. This overrides CLAUDE.md section 1 end step 5 for this session | User's instruction |

| S04+ | **CloudFront restored** (AWS Support unlocked it, 2026-12-18), replacing the Lambda-URL fallback. `OriginAccessControl` + `Distribution` (default origin: site bucket; `clips/*`, `out/*`, `utensils/*` to the media bucket; `raw/ audio/ stages/ frames/` have no route). `SiteBucketPolicy` and `MediaBucketPolicy` allow only `cloudfront.amazonaws.com` with an `AWS:SourceArn` condition on this distribution. Both buckets keep the public access block. `SiteFunction`, its log group and `backend/functions/site/` plus `tests/unit/test_site.py` deleted. API CORS = the distribution domain. Media bucket CORS stays on parameter `SiteOrigin` (a direct reference would be a dependency cycle), set to the CloudFront URL in a second deploy | The design as first written; no custom domain (no `us-east-1` ACM). Two change sets were shown and approved: first adds CloudFront, second sets the media CORS |
| S04+ | `config.json` (`{"api_url": ...}`) is now a plain object in the site bucket (it used to be built by the site Lambda). Uploaded by hand once. S12 must upload it as part of publishing the site, and re-upload if `ApiUrl` ever changes | No Lambda to build it any more |

| S05 | Rule-based labeller: unsure means no label at all (not `unsure: true`, which would raise a question instead) | Task text: "unsure means unplaced". The checker's missing-label rule then sends it to "We didn't understand" |
| S05 | Rule-based labeller gives a pan letter only when the segment names the pan ("कुकर में"). "इसमें" keeps its words with no letter | Pan identity from position or thread alone is never automatic (rule 17); S07 decides |
| S05 | A line with an ingredient and amount but no verb ("नमक दो चम्मच") gets time tag and vessel event `none`, unless it opens with "और" right after an add, which carries that add on | The action decides the tag; with no action the labeller claims none |
| S05 | Future tense with no time word ("जीरा डालेंगे") is unplaced; "अभी ... डालेंगे" is now, "बाद में ... डालेंगे" is later with `vessel_event: none` | Future tense alone is not "later" (measuring doc) |
| S05 | The retry text is ignored by the rule-based labeller | Rules give the same answer twice; the checker holds back what fails |
| S05 | User instruction: no AWS, sam or git commands this session; Claude did not commit | User's instruction |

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

10. **The failure path of the state machine is not verified live** (Catch to `MarkPartFailed`, the DynamoDB write of `$.error.Error` and `$.error.Cause`). Unit tests cover the Lambdas and the shape of the definition only. A cheap check: upload a non-audio file (no Transcribe cost) and look at the PART item.
11. **Slow uplink from this machine:** 3.7 MB took 79 s (and 120 s was not enough once). S09 needs retries, progress and patient timeouts for uploads from India to Sydney.
12. **Orphan data from S04 testing:** four unfinished multipart uploads under `raw/` (expire by the lifecycle rule after 1 day) and a few test recipes in DynamoDB (`3d6c4b78...`, `5b81c103...`, `cbbe3602...`, `13929862...` never ran; `a6bfde90...` is the good run).
13. **Transcribe cost and speed, first real number:** 41.6 s of audio cost about $0.004 (estimate at $0.006 a minute; the Sydney price is not yet read from a bill). Whole run from upload complete to `checked` took 33 s: audio 6 s, Transcribe 16 s, rest 11 s.
14. **Real-run output notes for S08:** Transcribe still gives "35 कटोरी" for the amount after "और", and "4 लोगों" as a digit. The checker raised one question (the suspect 35). Segment S9 "अरे जीरा तो पहले डालना था" shows an out-of-order moment for S07.

15. **Questions for the user from S05 (rule-based labeller):**
    - a. Should `labeller.label_segments` switch from the stub to the rule-based labeller now (local code only; it goes live on the next deploy you approve)? Planned as step 3 of "Left to do".
    - b. "X hone tak" where X is not in the sense table ("galne tak", a new colour word): leave it unplaced (current), or label it a look cue? Guessing the sense would break "nothing invented".
    - c. "जीरा डाल दिया" (perfective, no "humne", no "tha"): narrating now, or a recap? Currently unplaced.
    - d. Please check the Hindi in `backend/andaaz/rules/labeller_words.py` (verb stems, endings, time words, cue and texture words).
    - e. Is the S14-style choice right ("नमक दो चम्मच" with no verb keeps her amount but claims no time and no add)? The hand labels say now and add.

9. **What the checker cannot catch:** a label that is plausible but wrong, such as a wrong time tag or a real food word from another meaning. S07 adds time tag and pan rules; the rest depends on the labeller eval (S05, S06).

## Test results

- S05 (partial, 2026-12-18): `.venv/Scripts/python.exe -m pytest tests/unit`: 510 passed, 5 xfailed (unchanged; no tests for the new labeller yet). `ruff check` on the two new files: 1 warning (RUF007, use `itertools.pairwise`). Hand run of the rule-based labeller on the fixture: 26 of 26 labelled, `check_part` 0 failures, 2 correct questions, 12 of 26 identical to the hand labels and the other 14 differ only by the choices in the decision log.
- CloudFront restore (2026-12-18): `pytest tests/unit`: 510 passed, 5 xfailed (new `test_template_cloudfront.py`, 5 tests; removed `test_site.py`). `ruff` clean, `sam validate --lint` valid. Live through `https://d2n1h4siwsr3ab.cloudfront.net`: `/` and `/index.html` 200 text/html, `/config.json` 200, `clips/` test object 200 and byte-identical (sha256 match), `audio/` and `raw/` 403, http redirects 301, direct S3 URLs of both buckets 403, API preflight returns `Access-Control-Allow-Origin` of the CloudFront URL. Test objects deleted; only `config.json` left in the site bucket.
- S04: `.venv/Scripts/python.exe -m pytest -q`: 516 passed, 5 xfailed (rule areas for S07, S08, S13). `ruff check backend tests scripts`: clean. `sam validate --lint`: valid. Live: `scripts/run_part.py local/preflight.wav --yes` ran S3 to EventBridge to Step Functions to `checked` in 33 s, 26 segments from 105 words, 0 labels (stub), 26 on the "We didn't understand" list, 1 question. First attempts failed on the presigned-link bug and a 120 s read timeout (fixed, see decisions).
- Earlier: S03 484 passed and 74 of 74 planted errors caught; S02 372 passed; S01 37 passed plus a live curl test of the API (create 201, no token 403, wrong token 403, right token 201). No test calls AWS.

## Pending work

S01 remainder (Bedrock check) and S05 to S18 (`tasks/`), and prerequisites P1 to P8 (`TASK.md`).

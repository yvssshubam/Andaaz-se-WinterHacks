# Reference: what exists, field lists, earlier results

Moved out of `PROJECT_CONTEXT.md` in S05 to keep that file under 15 KB. Look things up here
by section (`grep -n "^## " docs/reference.md`); do not read it end to end. Decisions and
open issues stay in `PROJECT_CONTEXT.md`.

## Files by session

S00: planning files, `.claude/` settings and hooks, `docs/design/` (layout in `CLAUDE.md` section 7).

S01:

| Path | What it is |
| --- | --- |
| `backend/andaaz/store.py` | Zero-padded key builders, `raw_part_key`, `audio_key`, `stage_key(recipe, part, stage)`, `parse_raw_key` |
| `backend/andaaz/auth.py` | Edit token: `new_token`, `hash_token` (SHA-256), `token_matches` (constant time) |
| `backend/functions/api/app.py` | `POST /recipes`, `POST /recipes/{id}/parts`; class `Api` takes table, s3, settings, clock |
| `template.yaml`, `samconfig.toml` (gitignored) | Buckets, CloudFront with OAC, table 5/5 plus `gsi1` 2/2, api function URL, budgets |
| `.env.example`, `.gitignore` | Secrets hygiene, no AWS keys anywhere |

S02 (in `backend/andaaz/` unless noted):

| Path | What it is |
| --- | --- |
| `contracts.py` | Every data shape (fields below). `to_plain` / `from_plain` for JSON |
| `text.py` | `match_key(word)`: comparing words across nukta, vowel-sign, nasal and Latin spellings. Never shown or stored |
| `rules/number_words.py` | Word tables: numbers, units, "do" as a verb, idioms, particles |
| `numbers.py` | `read_amounts(words)`: one `AmountReading` per number phrase; `amount_at(words, positions)`; `variable_letter(unit)` |
| `transcript.py` | `words_from_transcribe(json)`, `low_confidence_words(words, 0.5)` |
| `segmenter.py` | `segment_words(words, part_number, pause_s=0.15)` |
| `ratios.py` | `ratio_within_vessel(line, line)`: exact ratio or None |
| `backend/schemas/labels.schema.json` | Labeller output. A test keeps it equal to `Label` in `contracts.py` |

S03, `backend/andaaz/checker/`:

| Path | What it is |
| --- | --- |
| `__init__.py` | Exports `label_and_check`, `check_part`, `check_recipe`, `join_only_added_links`, `read_answer`, `CheckSettings`, `LabelledPart`, `Level` |
| `retry.py` | `label_and_check(segments, ask_labeller, settings)`: retries once with the exact errors, holds back what still fails as `not_understood`. `ask_labeller(error_text or None)` returns a dict |
| `report.py` | `check_part` (before the join), `check_recipe(parts, lines, held_back, settings)` (after). A `Report` has failures, questions, notes, not_checked |
| `view.py` | `Issue`, `CheckSettings` (low_confidence, aliases, careful_segments), `RecipeView` |
| `invented.py`, `dropped.py`, `heard.py`, `lines.py`, `join_diff.py` | The rules, by area |
| `extensions.py` | Rule areas not built yet (S07, S08, S13). They raise; every report lists them in `not_checked` |
| `tests/eval/planted_errors/*.json` | 74 planted cases, run by `tests/unit/test_planted_errors.py` |
| `tests/fixtures/labels_part01.json`, `labels_two_parts.json` | Hand-written clean labels |

S04 (deployed, live run passed):

| Path | What it is |
| --- | --- |
| `backend/statemachines/part.asl.json` | Begin, IsDuplicate, PrepareAudio, StartTranscribe, Wait 20 s, PollTranscribe, Segment, Label, Check, ClipsNotBuiltYet. Any failure goes to MarkPartFailed (DynamoDB write) then Fail. Retries at most 2 |
| `backend/functions/{begin,audio,transcribe,segment,label,check}/app.py` | One Lambda per step: a class with injected clients (tests use moto) plus a lazy `handler` |
| `backend/andaaz/ffmpeg.py`, `stages.py`, `partstate.py` | ffmpeg command and duration; read/write `stages/` JSON; one-call PART update |
| `template.yaml` | `HindiWords` vocabulary (`andaaz-se-hindi-words`), `FfmpegLayer`, 6 functions with 7-day log groups, `PartStateMachine`, EventBridge rule on `raw/` |
| `scripts/fetch_ffmpeg.py` | Static ffmpeg (imageio-ffmpeg wheel, 79 MB) into `layers/ffmpeg/bin/` (gitignored). Run before `sam build` on a fresh clone |
| `scripts/run_part.py` | Creates a recipe, uploads a wav, waits, prints segments, labels and checker report. Never prints the edit token |

S06:

| Path | What it is |
| --- | --- |
| `backend/andaaz/lines.py` | `build_lines(parts)`: one `Line` per item, her prep words and amount words kept, line numbers `part*1000+n` |
| `backend/andaaz/linestate.py` | `save_lines(table, recipe, part, lines)`: replaces the part's `LINE#` items |

S05:

| Path | What it is |
| --- | --- |
| `backend/andaaz/labeller.py` | Picks the labeller by the `LABELLER` setting: `rules` (default), `stub` (no labels, `not_wired`), `bedrock` (raises: not built, S06). An unknown value raises |
| `backend/andaaz/labeller_rules.py` | The rule-based labeller (how it works: below) |
| `backend/andaaz/rules/labeller_words.py` | Its word tables. Needs a native Hindi check |
| `backend/prompts/labeller.md`, `join.md`, `second_opinion.md` | The three prompts. The labeller prompt has 7 worked examples (generated full answers); a test checks each against the schema and the checker |
| `backend/schemas/join.schema.json`, `second_opinion.schema.json` | Tool input schemas: join returns links only; second opinion returns yes, no or unsure |
| `tests/eval/labeller_sentences.yaml` | 30 eval cases with expected labels, each `hindi_checked: false` |
| `tests/eval/labeller_eval.py` | Scoring: right, wrong, abstained, invented values. Shared by the unit test and the script |
| `scripts/run_labeller_eval.py` | `--labeller rules` (free) or `--labeller bedrock --yes` (Nova Micro in Sydney, tool-calling, prints a cost estimate first). Bedrock not run yet |
| `template.yaml` | Parameter `Labeller` (rules, stub, bedrock; default rules) passed as `LABELLER` to the label and check functions |

## Deploy

Deploy: `sam deploy --no-execute-changeset --parameter-overrides AlertEmail=<email> SiteOrigin=<site url without trailing slash>`, show the change set, then `aws cloudformation execute-change-set`. Stack outputs (not secret): ApiUrl `https://wg72uyy74qtwpb3wghtrs4iave0figzy.lambda-url.ap-southeast-2.on.aws/`, SiteUrl `https://d2n1h4siwsr3ab.cloudfront.net`, media bucket `andaaz-se-mediabucket-g9uteonxfbaw`, table `andaaz-se-Table-LMCMG65O2J1S`, state machine `andaaz-se-part`. The site bucket holds only `config.json`; `/` returns 403 until S12 publishes the site.

## Decisions S01 to S04 (still apply)

| Session | Decision | Reason |
| --- | --- | --- |
| S01 | No Lambda layer yet: functions use `CodeUri: backend/` | Simpler; add a layer when needed |
| S01 | Token in header `x-edit-token`. Part number from an atomic counter on META, which also re-checks token, status and the 60 min cap. Daily per-cook limit (default 120 min) in `COOK#id / USAGE#date`; cook_id is client-supplied, so the limit is soft | Atomic writes avoid races |
| S01 | No reserved concurrency; Map `MaxConcurrency` 2 to 3 (account limit 10) | P3 result, user's choice |
| S01 | Multipart `complete` and abort endpoints not built: S09. `scripts/run_part.py` completes uploads with the user's credentials meanwhile; the browser never holds AWS keys | |
| S01 | Bedrock blocked until verification: stay behind interfaces, rule-based labeller as fallback (S05) | User's decision |
| S02 | One label per segment, with a list of `items` (each becomes a `LINE#`) | "jeera aur haldi daalo" keeps both |
| S02 | Segments cut at pauses of 0.15 s or more, plus before an amount or correction right after a finished amount. Under 0.6 s a pause never splits a number from its unit | The fixture gap before "do teen hari mirch" is 0.05 s. Check 0.15 on P8 recordings |
| S02 | A two-digit number ending in 5 before a household unit is suspect, no value (35 suggests saadhe teen, 25 dhai, 15 dedh). "Der" before a unit is suspect | User's rule. Transcribe loses the decimal point |
| S02 | "Aadhi katori" = 1/2 with fill unknown; fill `half` only for "aadhi bhari". "Do" after a verb before a unit and "do paav" are unparsed. Glass and ladle get variables G and L | Never guess; no double counting |
| S03 | Low confidence alone is a note; a question only on a correction or a careful segment (threshold 0.5). A suggestion only pre-fills a question | User's rules |
| S03 | Retry answer replaces the first only if it fails on no more segments. A correction naming no ingredient replaces the last amount before it. A clip starts up to 3 s early. `from_plain` never converts types | Safer results |
| S04 | Audio step writes mono 16 kHz FLAC. ffmpeg copied to `/tmp` and chmod-ed at run time | WebM Opus cannot go in m4a; Windows zips lose the execute bit |
| S04 | `Begin` claims a part with a conditional write on `execution_id`; duplicates end as `DuplicateEventIgnored` | S3 events can arrive twice |
| S04 | Transcribe vocabulary `HindiWords`: dedh, dhai, sawa, paune, paav, chutki, saade; nukta letters must be single characters | Checked live |
| S04 | API presigned links use SigV4 with virtual addressing (fixed an S01 bug). `awscrt` in requirements | Found by the first real upload |
| S04+ | CloudFront restored with OAC (site bucket default; `clips/ out/ utensils/` to media; other prefixes have no route). Bucket policies allow only this distribution. API CORS = distribution domain; media CORS from parameter `SiteOrigin`. `config.json` uploaded by hand; S12 must publish it | AWS unlocked CloudFront 2026-12-18 |

## Contract field names (`backend/andaaz/contracts.py`)

- Word positions are **1-based inside the segment**. Amounts are `Fraction`, saved as text ("7/4").
- `Word`: text, start, end, confidence. `Segment`: part_number, number, first_word, words; properties segment_id ("S4"), full_id ("P1S4"), last_word, start, end, text; `words_at(positions)`.
- `AmountReading`: status, positions, low, high, unit, unit_kind, unit_size, fill, pack_size, reason, suggested, suggested_words. Status is parsed, suspect (likely misheard), unparsed (not certain) or not_amount (grammar). **Only parsed can hold a value**.
- unit_kind: vessel, pinch, handful, real, packet, count, length, people, time, event, temperature, not_stated. `is_ingredient_amount` leaves out people, time, event and temperature.
- `Label`: segment_id, type, cue_sense, time_tag, time_tag_words, vessel_event, vessel, vessel_words, linked_segment, cue_words, texture_family, action_words, items, unsure, flags. `LabelItem`: ingredient_words, amount_words, prep_words (her participle right before the name: "कटे टमाटर", "कटा हुआ प्याज"; checker rule `prep_words_describe`). `LabelFlag`: verb_elided, cue_sense_guessed, optional (S05 and after; the checker refuses a flag that hides a claim; optional needs cue_sense taste and her condition in cue_words).
- `Line`: line_number, segment_id, type, her_words, start, end, ingredient, ingredient_words, amount_text, amount, variable, time_tag, cue_sense, vessel_event, vessel, phase, flags. The line builder (S06/S10) should copy label flags into line flags, and carry an item's prep_words (a `Line` has no field for them yet: add one, or keep them in her_words).
- `Vessel`: letter, her_words, role, contents, deciding_signals. `UtensilSize`: state, low, high, measure, source, shape, shape_error. `Question`: question_number, kind, segment_id, text, choices, prefilled, blocking, clip_number, answer, skipped. `Clip`: clip_number, kind, part_number, start, end, phase, chosen_frame.
- Checker levels: `failed` (retry once, then held back), `question` (only the cook can settle it), `note` (stored, never asked).

## Stage files and the PART item

Stage files per part: `stages/{recipe}/part-{nn}.{transcribe,segments,labels,checked}.json`. The raw labels file is the labeller's answer unchanged (the rule-based one adds an `unplaced` list with reasons).

PART item fields: status (`uploading`, `processing`, `audio_ready`, `transcribing`, `transcribed`, `segmented`, `labelled`, `checked`, `failed`), execution_id, audio_key, audio_seconds, transcribe_job, transcribe_key, segments_key, word_count, segment_count, labels_key, labeller_status (`rules`, `not_wired`), checked_key, label_count, not_understood_count, question_count, failure, failure_detail.

## How the rule-based labeller works (S05)

Each word gets a class: amount (from the S02 parser), number (time, whistles, people), verb (stem plus ending; kinds add, prep, cook, take, other), helper verb, cookware, "isme", function word, content (may name an ingredient) and refusal words. Verbs with their helpers form groups; the tense of a group (present, future, should_have, past, past_perfect, oblique, unclear) decides the time tag together with her time words. Rules in order: correction; not about the recipe (servings, "aaj ... banayenge", greetings); cue ("-ne tak", "jab tak ... na", "jab ... lage", "N seeti"); texture target; recap and the list after it; verb lines; lines with no verb (add now with `verb_elided` while cooking; a list after "chahiye" or "saamagri"; nothing claimed before cooking).

**Unsure means no label**: the checker's missing-label rule sends the segment to "We didn't understand". Refused: negation, "shayad", "itna/utna", "aise" outside a texture target, container or tool amounts, two pans, a non-pan place ("tel mein"), several actions, verbs not in the tables, future or unclear tense with no time word, two cues in one line, two senses in one cue, "ho gaya" with other words.

Known recall losses (safe): participles before an ingredient ("पिसी चीनी") count as a second action; "ढक के 5 मिनट पकाओ" is not joined; meaning-only "forgot" phrasings ("अरे ये तो रह गया था") have no pattern; "दाल को रात भर भिगो दो" is unplaced with the misleading reason `unit_without_number`. Without a known texture word, the subject stays in the target ("पुलाव खिला खिला").

## S05 result

The user scoped the session to local code and tests: no AWS, sam or git commands, so nothing is committed or deployed.

- **Rule-based labeller** (`backend/andaaz/labeller_rules.py`, word tables in `rules/labeller_words.py`). How it works: `docs/reference.md`. Fixture: 26 of 26 labelled, `check_part` 0 failures, the 2 right questions (S13 suspect "35 कटोरी", S15 low-confidence correction). Against the hand labels the only differences are the 13 pan letters it leaves out (S07 decides) and the S15 time tag.
- **Eval set** (30 cases): right 26, wrong 0, abstained 4, **invented values 0**, label accuracy 87%. Abstained: three meaning-only "forgot" phrasings and one verb not in the tables (open issue 15).
- **Bugs:** 7 found by probing and 1 by the eval, all fixed, each with a unit test (list in `docs/reference.md`).
- **Wired in:** `labeller.py` picks by `LABELLER` = rules | stub | bedrock (bedrock raises "not built yet (S06)"; an unknown value raises). Template parameter `Labeller` feeds both the label and check functions. State `LabelStub` renamed `Label`.
- **Label flags:** `verb_elided` and `cue_sense_guessed` (contracts, schema, fixture). The checker fails a flag that would hide a claim.
- **Prompts:** `labeller.md` (7 worked examples, each checked offline against the schema and `check_part`), `join.md` (links only, with evidence words), `second_opinion.md` (yes, no, unsure from her sentence only). New schemas `join.schema.json`, `second_opinion.schema.json`; a test keeps all three schemas inside what Bedrock tool schemas accept.
- **Eval runner:** `scripts/run_labeller_eval.py` (rules: free; `--labeller bedrock --yes`: Nova Micro in Sydney through one tool, cost printed first). Written, **not run**.

## Vocabulary review (after S05)

- **Vocabulary review** (after S05): 16 changes to `rules/labeller_words.py` and `labeller_rules.py`, each with a regression case in `tests/eval/vocabulary_cases.yaml` (69 cases, all `hindi_checked: false`, run by `tests/unit/test_labeller_vocabulary.py`). Fixed wrong output: cut-style words, "कुछ/सबको" and missing prep verbs no longer join the ingredient name; "दाल दो" (lentil, or "डाल दो" misheard) is unplaced instead of the amount 2; "यहाँ तक" is a gesture amount; Latin "pista" was read as the verb "pees". New: mix (mix in, or only stir), garnish, serve and "serve karte samay" (later); tempering and lid ("tadka lagao"); cues named by a sense word without "tak" ("tel chhodne lage", "ubaal aane do", "gulaabi ho jaaye"); heat control only after gas/aanch/flame; "ke rakh do"; "daalte jaao"; "kata hua pyaaz" as one name; "taiyaar hai"; Latin "dal ko". Words marked "(V)" in `labeller_words.py`.

## Rule labeller bugs found in S05 (all fixed, each with a test)

1 a promise was `add` (now `none`); 2 "रातभर" joined the ingredient name; 3 "आने दो" was not a verb; 4 "अभी जीरा" became the ingredient (time words are now function words); 5 Latin "banayenge" not read (yenge endings); 6 a cue linked to a step without the ingredient it names; 7 a line with two cues kept only the first (now unplaced). Plus, found by the eval: "जीरा भी था स्किप हो गया" read as a done marker (now "ho gaya" with other words is unplaced). Each has a unit test.

## Key numbers (from the design docs)

| Item | Value |
| --- | --- |
| Recording part | About 10 min; cue at about 9; soft cap about 12 |
| Upload split | 5 to 10 min pieces at pauses, a few seconds of overlap |
| Phase loop | 4 to 8 s muted. Cue clip 3 s with sound. "Aise" clip 2 s |
| Frame candidates | 6 to 8 per cue plus the "not yet" visit; at most 2 vision calls per cue |
| Questions | At most 6 corrections (target 3); at most 3 cook's tips; about 20 agent tool calls |
| Presigned links | 15 minutes. Lifecycle 7 days for `raw/ audio/ stages/ frames/` |
| DynamoDB | Table 5/5, GSI 2/2. Lambda 1 to 2 GB for ffmpeg and MediaPipe |
| Palm ratio | Frames from the 2 s before "katori"; skip hands turned over about 60°; 6 to 10 frames, middle value; katoris within about 15% are asked about |
| AR | Tilt 30° to 45°; width about ±5 to 10%; volume about ±15 to 30% (estimates) |
| Labeller test bar | Most labels right, zero invented numbers |
| Budget alerts | $5, $10, $15 actual, plus forecast over $15 |

## Earlier test results

- CloudFront restore (2026-12-18): 510 passed, 5 xfailed. `sam validate --lint` valid. Live: `/` 200, `/config.json` 200, `clips/` object 200 and byte-identical, `audio/` and `raw/` 403, http 301, direct S3 URLs 403, API preflight returns the CloudFront origin.
- S04: 516 passed, 5 xfailed; `sam validate --lint` valid. Live `scripts/run_part.py local/preflight.wav --yes`: S3 to `checked` in 33 s, 26 segments from 105 words, 0 labels (stub), 26 not understood, 1 question.
- S03: 484 passed, 74 of 74 planted errors caught. S02: 372 passed. S01: 37 passed plus a live curl test of the API (create 201, no token 403, wrong token 403, right token 201).

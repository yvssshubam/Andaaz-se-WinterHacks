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

S07 (pans, done moments, out-of-order; rules approved by the user 2026-12-18):

| Path | What it is |
| --- | --- |
| `backend/andaaz/timeline.py` | `place(view, second_opinion, recorded)`: one `Placement` per item (place: step, moved, before_you_start, side, promise, recap, mention, added_late, ask, none; `counted` once per ingredient; `same_as` for repeats). `match()`: exact name, else the only partial match |
| `backend/andaaz/second_opinion.py` | Interface `ask(sentence, quoted_words, ingredient)`; `safely_ask` (errors and odd answers are unsure); `AlwaysUnsure` (live default, D1), `RuleOpinion` (tests and demos), `FixedAnswers` (tests), `BedrockOpinion` (raises). Setting `SECOND_OPINION` = unsure \| rules \| bedrock (not in the template yet: S10 wires it) |
| `backend/andaaz/vessels.py` | `track(view, timeline, video, position)`: pans A, B, C by her words; `Assignment` (pan, signals, review); contents `Event`s (add, implied_add, transfer, forgotten; split portions); roles; `as_vessels(kitchen, lines)` for `VESSEL#` items. Video and position are `PanSignal` interfaces, `Unavailable` until S13 |
| `backend/andaaz/done_moment.py` | `classify(keys)` (not_yet, done, check); `find(view, timeline, kitchen)`: one `DoneMoment` per cue (how: confirmation, next_action, end_of_video; duration in her recording) |
| `backend/andaaz/state.py` | `work_out(view, ...)`: timeline, then pans, then done moments; recorded opinions from `CheckSettings.second_opinions` |
| `backend/andaaz/findings.py` | `Finding` (kind, question or note, choices, prefilled, blocking); `MAX_CORRECTION_QUESTIONS = 6`, target 3 (for S11) |
| `backend/andaaz/rules/kitchen_words.py` | Risky ingredients (hing, salt, chilli), role words, visit words. Entries need a Hindi check |
| `backend/andaaz/checker/time_tags.py`, `checker/vessels.py` | Label rules (every part) and state checks (whole recipe). `check_recipe` runs `work_out` and adds its questions and notes |
| `tests/fixtures/labels_dal_tadka.json` | The doc's dal, tadka and cashew garnish example, hand labels |
| `tests/eval/planted_errors/state.json` | 21 planted state errors (tampered timeline, kitchen, done moments) |

S07 question kinds (blocking in brackets): `move_needs_answer`, `forgot_where`, `when_added` (always); `promise_kept`, `recap_only`, `which_pan` (only on a hing, salt or chilli line; `which_pan` only when signals disagree or there is none); `prep_never_added`, `transfer_source`, `pan_left_over`, `role_mismatch`, `too_many_pans`, `done_not_shown` (never). Older rules: `correction_target`, question-level `low_confidence_amount` and `misheard_amount` always block; `unclear_amount`, `amount_shared` block on a risky line. Notes: `added_late`, `missing_from_recap`, `before_you_start`, `forgotten_in_recording`, `in_pan_without_add`, `moved_on_early`, `pan_assumed` (thread alone: `Assignment.assumed`, never grams; `Kitchen.confirmed_pan`). Card: `lines.amount_for_card` shows "amount unclear" for a suspected misheard amount.

S07 checker rules. Label (FAILED): `recap_adds_nothing`, `promise_adds_nothing`, `move_has_quoted_words`, `pan_letters_agree`, `transfer_names_source`. State (FAILED): `counted_once`, `every_mention_placed`, `before_you_start_listed`, `forgot_placed`, `move_backed`, `promise_tracked`, `recap_checked`, `prep_tracked`, `one_pan_at_a_time`, `contents_need_an_event`, `assignment_has_evidence`, `done_on_its_pan`, `duration_in_one_part`.

S08 (rule tables and grams; rules approved by the user 2026-12-19):

| Path | What it is |
| --- | --- |
| `backend/andaaz/view.py` | `RecipeView`, `Issue`, `CheckSettings`, `Priority`, `SavedAnswer` (moved out of `checker/`, which re-exports them) |
| `rules/sensitive_words.py`, `sensitive.py`, `checker/sensitive.py` | Sensitive lists, dish context (`sweet`, `drink`, `small`), one question per ingredient |
| `rules/number_words.py`, `numbers.py`, `checker/heard.py` | Mix-ups, lost numbers, 20 or more of a household unit. Reasons: `likely_misheard_fraction`, `_paune`, `_chutki`, `_large`, `unit_without_number` |
| `rules/weight_per_ml.py` | 41 foods, exact names only. Source: USDA SR Legacy 2018 household measures (NDB numbers in the file) |
| `rules/size_words.py` | Words that change nothing, and guesses ("maan lo", "lagbhag") that make a size line go to her |
| `rules/fill_factors.py` | Level 1, heaped katori 1.2 to 2.0, glass 1.0 to 1.2, spoon 1.5 to 2.0 (own geometry estimate, to weigh in S18), half 0.4 to 0.6 |
| `sizes.py` | `UtensilLink` (refuses any typical source), `read_statement` (one strict reader for "ek katori matlab 200 gram", used by labeller and checker), `said_sizes` (from `size_statement` labels) |
| `kitchen_set.py` | `link_vessel(view, recipe_id, name, unit, kitchen, confirmations)`: confirmed, confirmed_earlier, automatic, assumed or ask; `.for_grams()` gives the `UtensilLink` |
| `grams.py`, `checker/grams.py` | `GramsEngine(view, state, questions).for_line(line, link)`: `GramRange` or `NoGrams(Why)`. `check_grams` works shown grams out again |
| `card.py`, `checker/grams.py` | `card_amount(engine, line, result)`: her words, grams only within 10 percent of the middle, or the "Weigh one katori" hint. `check_cards` works it out again |
| `fill_habit.py`, `checker/fills.py` | "Level or heaped?" per cook and utensil; `same_fill_question` for a gram size she stated (a weighed katori asks level or heaped) |
| `corrections.py` | Which line holds her final amount; lines a correction makes doubtful |
| `servings.py` | Base servings from her words, `scaled` (no half pinch, add-slowly note) |
| `texture.py`, `checker/texture.py` | Her words first, family fits, `aise_needs_an_answer`, `texture_for_card` |
| `tests/eval/planted_errors/{grams,texture,sizes,card}.json` | 24 planted errors |

S08 questions: `sensitive_amount` (blocking), `aise_needs_an_answer`, `size_needs_a_food`, `fill_not_said`, `same_fill_as_her_size` (optional; the last two never stop grams), `size_food_never_added`, `low_confidence_mix_up` (blocking on a correction or careful line, else a note). Notes: `sensitive_line`, `size_said`. Failures: `texture_words_are_hers`, `texture_family_fits`, `size_statement_fits`, `grams_are_backed`, `grams_have_a_line`, `card_shows_what_is_known`. Priority: 1 safety, 2 blocking, 3 normal, 4 optional. Settings: `sensitive_answers`, `saved_sensitive`, `texture_answers`, `plain_weight_confirmed`, `fill_answers`, `fill_picks`, `same_fill_answers`.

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

## S09 backend (2026-12-19, Sonnet)

| Path | What it is |
| --- | --- |
| `backend/functions/api/app.py` | Routes: `POST /recipes` (optional `edited`, `servings_answer`), `GET /recipes/{id}`, `DELETE /recipes/{id}`, `POST /recipes/{id}/parts` (`kind` recorded, uploaded_part or whole; `extension`; `minutes`; `chunks`; optional `recorded_at`; answers may carry `warning`), `POST .../parts/{n}/complete` (`etags`), `DELETE .../parts/last`, `POST .../finish`, `DELETE .../finish` (S10: takes it back), `GET /cooks/{id}/kitchen-set` (count only). Error codes are in the code; the page maps them to words |
| `backend/andaaz/store.py` | `UPLOAD_CONTENT_TYPES`, `raw_part_key(recipe, n, ext)`, `raw_extension`, `recipe_prefixes` |
| `backend/andaaz/ffmpeg.py` | `parse_silences`, `plan_pieces` (5 to 10 minutes, 3 s overlap, at most 9 pieces), `piece_command`, `find_silences`, `cut_piece` |
| `backend/functions/audio/app.py` | Returns `{audio_key, audio_seconds, pieces: [{part, audio}]}`; one piece unless `part.whole` and over 10 minutes |
| `backend/functions/segment/app.py` | `drop_words_in_overlap` |
| `backend/statemachines/part.asl.json` | Begin, IsDuplicate, PrepareAudio, then Map `ProcessPieces` (3 at a time) holding Transcribe to Check |
| PART item (new fields) | `kind`, `whole`, `recorded_at`, `upload_complete`, `uploaded_at`; pieces: `offset_seconds`, `overlap_before`, `piece_of_whole`, `whole_seconds`, `raw_key` |
| META (new fields) | `whole`, `servings_answer`, `finish_requested_at` |
| `web/` | `index.html`, `style.css`, `config.js` (API_URL, DEV_SKIP_KITCHEN, written by the build), `js/app.js` (screens and flow), `js/queue.js` (upload engine), `js/storage.js` (IndexedDB and a memory twin), `js/recorder.js`, `js/recorder-logic.js`, `js/api.js`, `js/session.js`, `js/strings.js` (all Hindi), `dev/skip-kitchen.js` (development builds only) |
| `scripts/build_web.py` | Copies `web/` to `dist/web`, writes `config.js`, strips the dev-only blocks unless `VITE_DEV_SKIP_KITCHEN=1` |
| `tests/web/*.test.mjs` | 20 node tests of the engine and the recording logic; run by `tests/unit/test_web.py` |
| `backend/functions/api/app.py` (added) | `POST /recipes/{id}/parts/{n}/resume`; `finish` refuses `part_not_uploaded` while a part is unsent |
| `tests/unit/test_uploads.py` | 75 tests: formats, kinds, whole upload rules, order warning, complete, state, finish, discard, resume data, splitting, overlap, template permissions |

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

## Decisions S05 and vocabulary review (still apply)

| Session | Decision | Reason |
| --- | --- | --- |
| Vocab | 2026-12-18 | Opus | done | Labeller vocabulary review: 16 changes, 69 regression cases, eval 26 to 27 right, 0 invented. Not committed |
| S05 | 2026-12-18 | Opus | partial | Rule-based labeller wired in, 3 prompts, eval 26/30 right and 0 invented. Only the Hindi review left. Not committed (no git this session) |
| S05 | Rule-based labeller: unsure means **no label**, so the checker sends the segment to "We didn't understand" | Task text: unsure means unplaced |
| S05 | Pan letter only when the segment names the pan; "इसमें" keeps its words without a letter | Rule 17; S07 decides |
| S05 | Labeller chosen by one setting `LABELLER` = rules (default) \| stub \| bedrock; template parameter `Labeller` | User's answer 1 |
| S05 | "X hone tak" with an unknown X is a done_when_cue by its pattern, sense `look` with `unsure: true` and flag `cue_sense_guessed` (raises a question). Two senses in one cue, or two cues in one line, stay unplaced | User's answer 2 |
| S05 | "जीरा डाल दिया" while cooking = add now. Past tense with "pehle" = earlier. Only a list after "toh humne daala" (or similar) is a recap; a repeat add is left to the no-double-count rule | User's answer 3 |
| S05 | A verbless "नमक दो चम्मच" while cooking (or continuing an "और" add) = add now with flag `verb_elided`. Before cooking it claims nothing. After "chahiye" or "saamagri" it is a list line (time `none`) | User's answer 5 |
| S05 | Future tense with no time word is unplaced; "अभी ... डालेंगे" is now; "बाद में ... डालेंगे" is later with `vessel_event: none` | Future tense alone is not "later" |
| S05 | "Ho gaya" with other words is unplaced (not a done marker) | "जीरा भी था स्किप हो गया" means forgot |
| S05 | Prompt answers go through one tool per prompt (`record_labels`, `record_links`, `record_answer`) whose input schema is the JSON schema; checked in code | Nova Micro has no structured output (issue 5) |
| S05 | User instruction: no AWS, sam or git commands; Claude did not commit | User's instruction |
| Vocab | Mix with an ingredient is an add; with none it is a stir (cook step, no add, no link). Garnish with an ingredient is an add. Serve is a step with no add. "Serve karte samay" is a later time phrase | User asked to separate adding, mixing, prep, cooking and garnishing |
| Vocab | A cue without "tak" or "jab" ("-ne lage", "-ne do", "... ho jaaye", "X aane do") needs a sense word in the tables; otherwise the line stays a cooking step ("pakne do"). New senses: ubaal, bhaap, golden (look), seeti (sound), gal (touch) | The pattern alone is too loose here; a guessed sense would ask a question on every "pakne do" |
| Vocab | "दाल" before a "give" word (दो, दिया, दीजिए) is unplaced; Latin "dal" is the lentil only before a postposition or another verb | Transcribe may write दाल for डाल; reading it as lentil invents the amount 2 |
| Vocab | Heat levels (dheemi, kam, tez, low) are an action only right after gas, aanch or flame | "Namak kam kar do" is not cooking |
| Vocab | Item field `prep_words`: a participle before the name (bare: stems कट उबल भीग पिस छिल भुन, only at the start of a name and before the line's verb; with हुआ: any prep or cook stem). Never part of the name | User's decisions 1 and 2 |
| Vocab | S08: an item with prep_words never gets the plain ingredient's grams unless she confirms (recorded in `tasks/S08.md`) | User's decision 3; पिसी चीनी is not चीनी |
| Vocab | Conditional adds: taste cue on the condition (up to "तो"), flag `optional`, her amount kept. Other conditions ("ज़रूरत लगे तो") unplaced; a condition on a non-add step unplaced | User's decision 4 and approved rule |

## Decisions S07 (still apply)

| Session | Decision | Reason |
| --- | --- | --- |
| S07 | S07 rules as proposed (time tags, pan signals, contents, roles, done moments, checker rules; list in `docs/reference.md`, "S07") | User approved 2026-12-18 |
| S07 | D1: live second opinion is "unsure" (every move asks) until Bedrock; `RuleOpinion` only for tests and demos | Rule-based opinion shares tables with the rule labeller, so it is not independent |
| S07 | D2 (revised by the user before the commit): the thread alone assigns the pan as "assumed, tap to change" (note `pan_assumed`, non-blocking) and is never used for grams (`Kitchen.confirmed_pan` leaves it out). Only disagreeing signals, or none at all, ask. Video alone is not decided yet (S13) | Fewer questions; grams only from confirmed evidence |
| S07 | A suspected misheard amount ("35 कटोरी") is always a blocking question. Skipped, the card shows "amount unclear" with her clip, never the misheard number (`lines.amount_for_card`, S16 must use it) | User's rule |
| S07 | An add moves an item out of another pan only with "ऊपर से" or serve words and the exact name (cashew garnish); otherwise it is a new add (salt into dal and into tadka). "One pan at a time" compares each added item, not names | Found while applying D2: "hari mirch daalo" was read as moving the earlier mirch |
| S07 | D3: prepped and never added is a non-blocking question. D4: recap matches exact or a unique partial name; adds missing from the recap are notes. D5: no transfers in the rule labeller yet | User's decisions |
| S07 | Blocking: moves, forgot and earlier placement, corrections always; hing, salt, chilli lines when risky; everything else skippable. S08 adds sensitive amounts and two-meaning words | User's rule |
| S07 | A cue linked to a step is part of that step ("पहले" skips it); only cook verbs or cues mark a pan as cooking (kneading does not); the 30 s explained-after rule and durations only within one part | Found while testing the pulao and dough cases |

## Decisions S08 (still apply)

Moved word for word from `PROJECT_CONTEXT.md` on 2026-12-19.

| Session | Decision | Reason |
| --- | --- | --- |
| S08 | D1: sensitive and savoury lists, drink rule from the dish name, shimla and kali mirch are not chilli. D2: heap ranges (katori replaced, see below), a spoon to 2.0. D3: lines that put nothing in a pan get no grams. D4: her gram size holds for that food only | User approved 2026-12-19 |
| S08 | D5: grams from her own statement are still a range (width replaced, see below). D6: sensitive in real units is a note. D7: a saved answer saves the question (same ingredient, dish kind and amount) but never allows grams. D8: a cup is her utensil, no standard cup | User approved 2026-12-19 |
| S08 | Corrections always block; only the order of blocking questions follows ingredient risk. Nothing is dropped before S11 | User's condition |
| S08 | Rice or dal soaked, ground or roasted earlier in the recording gets no plain-ingredient grams until she confirms; washing does not count | User approved 2026-12-19 |
| S08 | Only saved sensitive and misheard answers never allow grams. A vessel link confirmed in an earlier recipe counts (`kitchen_set.py`); the size is read from the vessel. Automatic after 3 recipes that all picked the same vessel, always shown; ever a different final pick: never automatic, always the pre-filled question. Only her final pick in a recipe counts; after a vessel of that kind is added, only newer taps do. With several katoris, 1 or 2 confirmations: pre-filled question | User's decisions, 2026-12-19 |
| S08 | New label type `size_statement`: adds nothing, code reads the size. A "sorry" after it blocks and the size is not used; a food named only there is asked about | User asked; the line was on the "We didn't understand" list |
| S08 | `RecipeView` and settings live in `andaaz/view.py` (`checker/view.py` re-exports them) | `andaaz.state` could not be imported before `andaaz.checker` |
| S08 | Estimation only: every size and gram value is a range, from every source. What she states: 30 percent each way (`SAID_WIDTH`, provisional). Interval arithmetic: number x size x fill x weight, worst cases multiplied, no narrower method. Shown outward to 10 g (5 g below 50 g), never a midpoint. A "standard" katori is never hers. CLAUDE.md rule 6 edited to match | User's decisions, 2026-12-19. Change no width without their approval |
| S08 | `card.py`: grams only when high over low is at most 1.1/0.9 (before rounding), else her words, the fill and "Weigh one katori". Replaces the wide flag. `fill_habit.py`: "Level or heaped?", optional, per cook and utensil, counted like the katori rule. Her gram size stays wide until she says "same as your 200 g katori". "ek katori 200 ml ki hoti hai" for one only | User's decisions, 2026-12-19 |
| S08 | Heaped katori 1.2 to 2.0 (no fill word 1 to 2.0), glass 1.0 to 1.2: own geometry estimate. "Weighed by her": 5 percent each way (America's Test Kitchen, under 3 percent for the same method), level katori to level line only; any other fill multiplies by the fill range | User approved 2026-12-19 |

## S08 live run (moved from PROJECT_CONTEXT, 2026-12-19)

Details: `docs/reference.md`, "S08" (also "S06 live run", "S07 result").
- Pulao: 9 questions now (hing, and level or heaped for her spoon and katori), 4 blocking. Over 6: only S11 applies the limit. With test sizes the engine gives only the ghee a range (about 5 to 25 g), and the card shows no grams for it: too wide for the display rule (within 10 percent of the middle).
- No live recipe shows grams yet: utensil sizes come from S12, S15 and S17.
- **Live run** (2026-12-19, `scripts/run_part.py local/preflight.wav --yes`, recipe `1091283db90cf6c6f98e66970d8a2d31`, kept in DynamoDB as test data): `checked` in 54 s (S06: 34 s, Transcribe was slower), 26 segments, 26 labels, 0 retries, 0 not understood, 27 lines, 2 questions (S13 misheard "35 कटोरी", S15 low confidence), 2 notes (S12, S16). About $0.004 (estimate). Labels, questions and notes are the same as local. `check_recipe` and `card.py`, run locally on the live output, give the same 9 questions and no grams on any line.

## Issues 20 to 23: title, servings, replaced lines, question wording (2026-12-19, Opus)

| Path | What it is |
| --- | --- |
| `recipe_info.py` | `read_title(said)`, `gives_recipe_info(said)` (one reader for labeller and checker), `recipe_info(view)`: title and servings as separate fields, each with its own question |
| `rules/title_words.py` | Frame words, words that are no dish name, "pehle" and "ismein" (a step, not the title) |
| `rules/question_words.py` | All approved question texts and buttons. `wording(kind, variant)` raises for a type without wording |
| `servings.py` | `servings_in(said)`, `Servings.doubt` (range, hedged, large, per_person), `answered_servings("3-4")` |
| `checker/recipe_info.py` | `check_saved_info(view, title, servings)`: refuses a title or count that is not hers. S10 calls it before saving |
| `checker/invented.py` | Rule `recipe_info_fits`: the label and the code must agree, and the line adds nothing |
| `lines.py` | `Line.replaced_by`, `lines_for_card`; checker rules `replaced_line_is_marked`, `replaced_line_on_card` |
| `contracts.py` | Label type `recipe_info`, `Button(value, hindi, hinglish)` |
| `amount_answers.py` | Her answers to "did you say this?" and "how much?": `her_answer`, `is_settled`, `is_denied`, `answer_for_card`, `amount_in` |

- Flow: the label says "this line gives the title or servings" and points at no words; code reads them. Clear and only one: set. Anything else: an optional question, pre-filled only when there is one reading.
- Title set only from "aaj ... banayenge", "aaj ki recipe hai ..." and "aaj ki recipe ... hai". Asked: several names, "ke saath", a named pan, a hedge, a possessive, a step word, no "aaj".
- "Aaj ki recipe ... hai" also fits "aaj ki recipe healthy hai", so one word alone ("poha") only pre-fills the question, and a line with only describing words (`DESCRIBES`) names nothing. "Naya" stays in a name ("naye aaloo ki sabzi"); alone ("kuchh naya") it is no name.
- Servings set when one number from 1 to 19 is said plainly. Asked: a range, a hedge, 20 or more ("34" offers "3-4" and "34"), different numbers, one person with an amount. A "nahi" in the line: nothing is read.
- `Issue.message` is Hindi for questions, `hinglish` beside it, `log_detail` holds the old English reason. Failures and notes are unchanged (logs only).
- "Did you say this?" (`misheard_amount` with a guess, `low_confidence_amount`, an unsure sensitive amount) has "हाँ, यही कहा था" and "नहीं, कुछ और कहा था". The answer goes in `CheckSettings.amount_answers[issue.answer_to]` (key "P1S2/1": the line and the first word of the amount). After a no: blocking `misheard_amount` with no buttons, card "amount unclear", no grams, until she types the amount. `Line.amount_answer` holds what the card shows; `amount_text` and `amount` stay as recorded. Checker rule `her_answer_is_on_the_line`. After a yes, a pinch still gets "chhoti or poori?".
- "नहीं, बदलो" on a sensitive amount asks how much. A typed amount gives no grams yet (`Why.HER_ANSWER`).
- "यहीं ठीक है" only for `move_needs_answer` (`ASKS_IF_PLACED_RIGHT`).
- Pans: her name for it, else her first sentence that is surely about it, plus contents only when no assumed pan put them there (`Item.known`). Two that read the same, or nothing to show: no buttons, she types. Never "first pan".
- Utensils: `this_utensil`, `in_this_utensil`, grammar by the word she said (`UTENSILS`).
- Questions without buttons (she types): misheard_amount without a guess, unclear_amount, low_confidence_mix_up, labeller_unsure, amount_shared, cue_has_a_step, correction_target, sensitive_amount without an amount, role_mismatch, pan_left_over, too_many_pans, done_not_shown, size_needs_a_food, size_food_never_added, an empty title.

## S06 live run (2026-12-18, Sonnet)

Line builder `backend/andaaz/lines.py` (one `Line` per item, carries `prep` and `prep_words`, label flags copied), writer `linestate.py`, check Lambda saves `LINE#` items and re-checks them with `check_lines` (a failure stops the part). `Line` has new fields `prep`, `prep_words`; `check_lines` fails a line that drops, retypes or mis-points prep words. Deployed (change set approved by the user, `Labeller=rules`). `python scripts/run_part.py local/preflight.wav --yes`: upload to `checked` in 34 s (audio 5, Transcribe 16, rest 13), 26 segments, 26 labels, 0 retries, 0 not understood, 2 questions (S13 misheard "35 कटोरी", S15 low confidence), 27 `LINE#1001` to `LINE#1027` in DynamoDB. Recipe `6cbe258b269e08a6b5b8a2f8a0c4ef88`. Cost about $0.004 (Transcribe only).

## S07 result (2026-12-18, Opus, rules approved by the user)

Modules `timeline.py`, `vessels.py`, `done_moment.py`, `second_opinion.py`, `state.py`, `findings.py`, `rules/kitchen_words.py`; checker `time_tags.py` and `vessels.py` replace the S03 stubs. File list, question kinds and rule names: `docs/reference.md`, "S07". Pulao (real Transcribe words, rule labeller and hand labels both tested):
- With a recorded second opinion of yes: जीरा moves after S5 "घी गरम होने दो"; S10 is the same jeera "added late" (note). With no, unsure or an error: a blocking question, prefilled S5.
- Final questions (yes recorded): S13 misheard "35 कटोरी पानी" (blocking), S15 correction low confidence (blocking), S8 टमाटर prepped never added (non-blocking), S19 धनिया promise (non-blocking), S26 मटर recap only (non-blocking). Live default (D1 unsure) adds S9 जीरा move (blocking): 6 in all, 3 blocking.
- Recap adds nothing; S3 soaked चावल under Before you start, counted once at S12. One pan (कुकर), no pan questions. S7 cue done at S10 (next action, 8.1 s); S18 whistles done at S20 (confirmation within 30 s: no duration).
- Doc worked example: exactly two questions. Dal, tadka and cashew: contents match the doc table, roles tadka and garnish.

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

Limits found in the vocabulary review (open issue 15b, moved word for word on 2026-12-19):
**Rule labeller limits (safe, unplaced) after the vocabulary review:** "पूरी" is read as "whole", never the bread ("पूरी तल लो" loses it); "थोड़ा" is never an amount (the line keeps her words, no amount); "निकाल लो" and transfers wait for S07; "जीरे का तड़का" is unplaced; a participle after a name ("प्याज कटा टमाटर डालो") is unplaced; bare participles cover six stems only. Earlier gaps: meaning-only forgot phrasings ("अरे ये तो रह गया था", "इसका तो ध्यान ही नहीं रहा"), verbs not in the tables ("सर्व करना"), participles before an ingredient ("पिसी चीनी"), "ढक के 5 मिनट पकाओ". The Bedrock labeller (S06) should do better; compare on the same eval.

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

## S05 and vocabulary review summary (moved from PROJECT_CONTEXT in S07)

- S05: rule-based labeller wired in (`LABELLER` = rules | stub | bedrock), three prompts, 30-case eval, label flags `verb_elided` and `cue_sense_guessed`. No AWS, sam or git commands that session.
- Vocabulary review: 16 changes, regression cases in `tests/eval/vocabulary_cases.yaml`. Eval before 26/0/4, after 27/0/3, 0 invented.
- Follow-up (approved): item field `prep_words` (rule `prep_words_describe`); conditional adds are taste cues with flag `optional`. 7 planted errors added (82 of 82). Vocabulary cases 84.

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

- S08 (2026-12-19): 1498 passed, 1 xfailed (pictures, S13). Planted errors 132 of 132. Labeller eval 27 right, 0 wrong, 3 abstained, 0 invented.

- S06: 788 passed, 5 xfailed. Planted 82 of 82. `sam build` ok, live run passed.
- Follow-up (prep_words, optional): 762 passed, 5 xfailed. Planted 82 of 82. Eval 27/0/3, 0 invented. Vocabulary cases 84: 71 right, 13 unplaced as expected.
- Vocabulary review: 726 passed, 5 xfailed. Eval 27/0/3, 0 invented.
- S05: 649 passed, 5 xfailed. Eval 26/0/4, 0 invented. Fixture 26/26 labelled.
- CloudFront restore (2026-12-18): 510 passed, 5 xfailed. `sam validate --lint` valid. Live: `/` 200, `/config.json` 200, `clips/` object 200 and byte-identical, `audio/` and `raw/` 403, http 301, direct S3 URLs 403, API preflight returns the CloudFront origin.
- S04: 516 passed, 5 xfailed; `sam validate --lint` valid. Live `scripts/run_part.py local/preflight.wav --yes`: S3 to `checked` in 33 s, 26 segments from 105 words, 0 labels (stub), 26 not understood, 1 question.
- S03: 484 passed, 74 of 74 planted errors caught. S02: 372 passed. S01: 37 passed plus a live curl test of the API (create 201, no token 403, wrong token 403, right token 201).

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

Deploy: `sam deploy --no-execute-changeset` (parameters are in the gitignored `samconfig.toml`, `parameter_overrides`; full steps in `docs/deploy-runbook.md`), show the change set, then `aws cloudformation execute-change-set`. Stack outputs (not secret): ApiUrl `https://wg72uyy74qtwpb3wghtrs4iave0figzy.lambda-url.ap-southeast-2.on.aws/`, SiteUrl `https://d2n1h4siwsr3ab.cloudfront.net`, media bucket `andaaz-se-mediabucket-g9uteonxfbaw`, table `andaaz-se-Table-LMCMG65O2J1S`, state machine `andaaz-se-part`. The site bucket holds only `config.json`; `/` returns 403 until S12 publishes the site.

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

## Decisions S06 to S10 step 1, in full (moved from PROJECT_CONTEXT, 2026-12-19; all still apply)

S01 to S04 decisions are in `docs/reference.md`, "Decisions S01 to S04"; S05 and vocabulary review decisions (labeller rules, flags, prep_words, optional) in "Decisions S05 and vocabulary review". They all still apply.

| Session | Decision | Reason |
| --- | --- | --- |
| S00 | No subagents; Sonnet default, Opus by `/model opus`; costly or destructive AWS commands always ask; Claude never pushes | User's rules, Claude Pro usage, budget |
| S00 | $200 credits, $20 pause limit, no cross-Region features, Sydney not Mumbai (design docs overridden through `CLAUDE.md`) | Project AWS setup, user's choice |
| S00 | CLAUDE.md trimmed in S06, S12, S18; this file condensed at 15 KB | CLAUDE.md is sent with every message |
| S06 | Line numbers are `part * 1000 + n` (`LINE#1001`), so parts running in parallel never collide; raises above part 9 or 999 lines per part. S10 may renumber after the join | User approved 2026-12-18 |
| S07 | All S07 decisions still apply | `docs/reference.md`, "Decisions S07" |
| S09 | A whole upload is one part at first. The audio step cuts it into 5 to 10 minute pieces (a pause between 8 and 10 minutes, else 10) and each piece becomes its own part (`PART#01` to `PART#0k`, at most 9) for the Map state. Pieces start 3 s early; words that end inside that overlap are dropped from the later piece. A recorded part or an upload in parts is never cut. No piece is ever shorter than 5 minutes unless the whole is under 10 | Keeps the one-part-one-pipeline shape and the `part * 1000` line numbers |
| S09 | The server numbers parts, and "older than part N" is a warning in the response (from the file's last-modified time), never a refusal. Discard last part refuses while the part is being processed (`part_still_processing`). Discarding everything is refused while `processing` or `published` | Never race the pipeline |
| S09 | Failed uploads never trap her (user's rules a to h): parts go up one at a time in order; the local copy (IndexedDB slices, or the file she picks again, checked by name, size and lastModified) is deleted only after `/complete`; a retry resumes from S3's own part list (`/parts/{n}/resume`); 3 retries with 1, 3, 8 s waits, then [फिर से भेजें] and [हटाएँ]; 4xx answers are not retried; discard deletes only the unsent part (server route only if it reached the server); the tab hidden pauses tries instead of spending them; low space is warned before recording | User's decision |
| S09 | The kitchen-set gate is a hard block. The only way past it is a development build (`VITE_DEV_SKIP_KITCHEN=1 python scripts/build_web.py`); a normal build removes `web/dev/`, the marked blocks and the string. The page reads nothing from its address (a test checks) | User's decision |
| S09 | Whole uploads stay capped at **60 minutes** (user confirmed 2026-12-19). The browser refuses only a length it can read and that is over 60. An unreadable length is allowed: the browser tells the server all the room left, and the audio step fails the part with `failure_code` over_60_minutes and `failure_minutes`, which the page shows with the same Hindi message | User's decision |
| S09 | A recorded part is cut over to the next one by itself at 14.5 minutes (the server refuses over 15), with the line "हिस्सा N शुरू हुआ". Before that she is only asked to stop (9 min cue, 12 min softer cue). Approved by the user | Never a failed upload for a long tadka |
| S09 | `GET /cooks/{id}/kitchen-set` returns only a count of utensils; the cook id is not a secret strong enough for sizes or names. Resume uses the recipe id and edit token kept in the browser | No cook-level login exists |
| S08 | All S08 decisions still apply. Most used: every size and gram value is a range (her stated size 30 percent each way, weighed 5 percent); grams only when high over low is at most 1.1/0.9; change no width without the user. Corrections always block. Nothing is dropped before S11. A saved answer never allows grams | `docs/reference.md`, "Decisions S08" |
| Issues 20 to 23 | Label type `recipe_info`. Title and servings are her words only, separate, optional, never blocking. No title: empty, she may type one, never a general name like "My Recipe" | User approved 2026-12-19 |
| Issues 20 to 23 | 20 or more people is asked, never refused; a possible misheard range shows both readings ("3-4", "34"). Ranges and hedges stay and pre-fill. Negation gives no count. Several dishes: none is picked | User's conditions |
| Issues 20 to 23 | Questions in everyday Hindi by default, Hinglish stored too, the reason only in `log_detail`. No type without approved wording (a test checks) | User approved 2026-12-19 |
| Wording | No wording may make her feel she made a mistake. "Nahi, kuchh aur kaha tha" always leads to the real amount: never a line with no amount and no open question. "Yahin theek hai" only for a step's place. No pan name or number is ever made up. "Naya" stays in a title. Open issue numbers are never reused | User, 2026-12-19 |
| Issue 22 | A replaced amount never reaches the card. The old line stays, marked `replaced_by`. A "sorry" with no clear target keeps both, behind a blocking question | User's decision |

| Live run 1 | More than 4 spoons of a spice or of salt is a blocking safety question with no stored value. Never for oil or ghee. A question only, no value is ever filled in (`rules/spice_words.py`, `doubted.py`) | User approved 2026-12-19 |
| Live run 1 | The digit "1" before one of her own units is a blocking question ("एक" is not). One false alarm on the jaggery is accepted. If the cap of 6 is reached, safety questions come first | User approved 2026-12-19 |
| Live run 1 | An amount followed by "नहीं" is taken back: never a value, never asked as "did you say this?". The next line gives the new amount if it names the same thing or nothing; otherwise a blocking question (`numbers.is_taken_back`) | User approved 2026-12-19 |
| Live run 1 | A condition cut off by a pause stays on the line as `Line.only_if`, in her words. **S16 must show it next to the add.** Drops (`UnitKind.DROP`) never give grams or a fraction | User asked for fixes 5 and 8 |
| Live run 1 | The Finish tap is remembered in the browser until the server has it, is sent even from a hidden tab, and is sent again on the next visit. Continuing the recording takes it back | User asked for fix 7 |
| S10 | Retry a failed part at most 2 times; "go on without it" and [हटाएँ] are there the whole time. A failed part is never left out silently. Rule-based join for two link types only (a cue and a correction at the start of a part); anything unsure is a question. New names: status `finish_failed`, items `PHASE#` and `STEP#`, kept private prefix `drafts/`. The Hindi of the finish screens is approved; "the draft screen is not built" is temporary until S12 | User approved 2026-12-19 |
| S10 | The save step must survive DynamoDB throttling (5 write units): retries with backoff, and a test that throttles partway | User, 2026-12-19 |
| S10 | The edit token stays in the browser after Finish. Finished recipes move to `andaaz.earlier` when she starts a new one. A repeated Finish is a 200 with the status; going on recording (`DELETE /recipes/{id}/finish`) or adding a part takes Finish back on the server | Without the token she could never answer a question on her draft |

## Open issues 1 to 35, in full (moved from PROJECT_CONTEXT, 2026-12-19)

`PROJECT_CONTEXT.md` keeps one line for each number, and is the one to update. Details are here.

1. **The "15 value-integrity requirements"** are not a numbered list in either design doc. `CLAUDE.md` section 5 compiles the 17 rules the docs state. If a separate list of 15 exists, paste it.
2. **"(A)" in the measuring doc** is read as "Assumption".
3. **Assumptions to weigh in S18:** heap factors (own geometry: katori 1.2 to 2.0, glass 1.0 to 1.2, spoon 1.5 to 2.0; a cup counts as a katori), weighed width 5 percent, weight bands (powder 15, grain and soft 5, liquid 2 percent), besan (looks light), split dals (USDA weighed whole ones).
4. **The 15% katori threshold** is a guess, set from P6 photos and S15.
5. **Nova Micro has no Bedrock structured outputs** (checked 2026-12-17); it does tool calling. S05 prompts and the eval runner use a tool schema. Nova Lite not checked.
7. **Digit words get almost no time in Transcribe** ("35" lasts 0.02 s after a 1.1 s gap). Clips must start before the gap (S08, S13).
8. **Hindi needs a native check:** `rules/number_words.py`, `rules/labeller_words.py` (new entries marked "(V)"), `tests/eval/vocabulary_cases.yaml` (84 cases), `tests/eval/labeller_sentences.yaml` (all 30 `hindi_checked: false`), the sentences in `tests/unit/test_labeller_rules.py` and `backend/prompts/labeller.md`. The user said they will check `labeller_words.py`. S08 added `rules/sensitive_words.py`, the mix-up lists in `number_words.py` and the food names in `rules/weight_per_ml.py`. Issues 20 to 23 added `rules/question_words.py`, `rules/title_words.py` and the people words in `number_words.py`. "मात्रा" is to be tried with real users. Live run 1 fixes added `rules/spice_words.py`, the "बूँद" unit, "फेट", and the squeeze, water and hand words in `labeller_words.py`, plus the page text `tapFinish`.
9. **What the checker cannot catch:** a plausible but wrong label (wrong time tag, a real food word in another meaning). S07 adds time tag and pan rules; the rest rests on the eval.
10. **State machine failure path not verified live.** Cheap check: upload a non-audio file and look at the PART item.
11. **Slow uplink:** 3.7 MB took 79 s. S09 built retries, progress and a 5 minute chunk timeout; not tried on a real slow link.
30. **S09 limits:** a file whose length the browser cannot read is claimed as all the remaining minutes until the audio step measures it, then `total_seconds` takes the real length. "इसी के साथ ख़त्म करें" with an unsent part tells her to resend or delete it first. Resume of a recording needs the same phone and browser (the edit token and the saved copy live there). No picture step exists in S09 (utensil photos are S12 and S17), so nothing optional needed a skip.
28. **Minutes are the browser's claim until measured.** The audio step now replaces a part's claimed seconds with the real ones in `META.total_seconds` (once per part). Her daily count is corrected the same way (limit is 120 minutes a day, `DailyMinutesPerCook`). Also fixed in S09: a single request larger than the daily limit used to pass when the cook had no usage yet.
29. **`raw/` is deleted after 7 days** by the lifecycle rule, but "Watch how she did it" (S13) plays her original clip. S13 must cut the clips into `clips/` (kept) before then.
12. **Orphan S04 test data:** test recipes `3d6c4b78...`, `5b81c103...`, `cbbe3602...`, `13929862...` in DynamoDB (`a6bfde90...` is the good run).
13. **First real cost:** 41.6 s of audio about $0.004; upload complete to `checked` 33 s (audio 6, Transcribe 16, rest 11).
14. **S08 limits:** size lines with an action, a hedge ("samajh lo"), or no number and no meri/hoti/aata still go to her. A "saamagri" list gives the heading itself a pan and an ingredient (S05 and S07 behaviour, seen in S08). "पाने दो कटोरी", "सादे तीन कटोरी" are unclear or unplaced, with no suggestion.
15. **S15, S17:** the doc gives AR volume 15 to 30 percent but no single figure, and no width at all for a palm-ratio size. Ask before choosing.
15b. **Rule labeller limits (safe, unplaced):** "पूरी" the bread, "थोड़ा" as an amount, transfers, "जीरे का तड़का", some participles and verbs, meaning-only forgot phrasings. Full list: `docs/reference.md`, "How the rule-based labeller works". Compare Bedrock on the same eval.
17. **Assumed pans (S07, D2 revised):** until S13 video exists, unnamed lines with several pans open follow the thread as assumptions (`labels_two_parts`: 4 lines). A wrong thread puts an item in the wrong pan until she taps to change; grams never use it.
18. **Done-moment visits are read from unplaced lines too** ("अभी नहीं हुआ" is unplaced by the rule labeller because of the negation). Code reads her words with `kitchen_words`; the line still goes to "We didn't understand".
19. **Rule labeller and pans:** it gives no letter for "इसमें", so pan letters come only from named cookware; the thread is code's last pan used. Bedrock may add letters.
16. **Labeller prompt examples are generated** (by a script, from the rule labeller's own reading plus hand fixes) and checked by tests, but the Hindi and the choice of examples need the user's eye before Bedrock uses them.
20 to 23. **Fixed 2026-12-19, numbers not reused:** 20 servings, 21 title, 22 replaced amounts on the card, 23 question wording (`docs/reference.md`, "Issues 20 to 23").
24. **Title and servings limits (safe, asked or left empty):** a title split by a pause over two segments; "चिकन दो प्याज़ा" and "दो कप के लिए" stay unplaced, but the question or reader still sees them; "आज की रेसिपी पोहा है" (one word) is asked, pre-filled; "आज की रेसिपी का नाम ... है" is not read. A phrase of two or more words that is no dish and is in no table ("आज की रेसिपी माँ की याद है") would be set as the title.
    **Known limitation, accepted by the user 2026-12-19:** "आज की रेसिपी माँ की याद है" is set as the title "माँ की याद", because code cannot tell it from a dish. No extra title filtering is to be added. A one-word title is never set, only pre-filled for confirmation.
25. **Wording (approved 2026-12-19):** the unnamed pan left over, the same-fill question, the sensitive and unsure question (names her amount and ingredient; with no ingredient it falls back to `low_confidence_amount`) and the pan count. `too_many_pans` shows a count only when every pan is named in her words and no line's pan is assumed or open; otherwise it asks only "क्या हर स्टेप सही बर्तन में है?".
26. **Texture buttons (decided 2026-12-19):** नरम = soft, मुलायम (बिना गाँठ) = smooth. Her spoken मुलायम is still read as soft (speech parser unchanged).
31. **Transcribe writes some fractions as whole numbers (live run 1). Now asked, not solved:** "सवा चम्मच" became 12 and "पाव" became "1", at confidences that do not separate right from wrong ("3.5" was right at 0.20). Still unseen by any rule: a wrong number that looks normal, such as 3 spoons of a spice, or 12 of something that is not a spice.
32. **Fixed 2026-12-19 (live run 1):** "2.5 नहीं", "एक 1 चम्मच तेल", the cut-off "अगर", squeezing water out, and "हल्के हाथ", "फेट", "बूँद तेल" as names. Limits: the oil question is not blocking (oil is no risky ingredient); "अगर ... / add" without "तो" is not linked; "फेट लीजिए" and "हल्के हाथ से धोना है" go to "We didn't understand".
33. **Rule labeller coverage (live run 1):** 103 of 156 segments unplaced (107 after the fixes: wrong labels became unplaced). By hand, for the 103: 15 hold an amount, 23 a step, 5 a condition, 4 say which utensil, 1 the servings, 31 tips or reasons, 24 talk.
34. **Finish was never sent (live run 1), fixed and confirmed in live run 2** (`finish_requested` true). `status` stays `recording` until S10 step 2.
35. **Found in S10, fixed locally, not run live:** after a whole upload was split, Finish was refused (`part_not_uploaded`) and the page offered a delete that removed the whole recording; one failed piece stopped the other pieces for ever; the page threw away the edit token. A part run whose piece failed now ends green in Step Functions: look at the `PART#` item, not at the run's colour.
27. **An amount she types gives no grams yet**, and "आपका यह गिलास?" has no question type until S11 or S12.

## Live checks, session log and test results up to S10 step 1 (moved from PROJECT_CONTEXT, 2026-12-19)

Recipe `1091283db90cf6c6f98e66970d8a2d31` (kept in DynamoDB as test data), its saved segments relabelled locally. Title "मटर पुलाव", servings 4, salt once ("डेढ़ चम्मच"), no failures, 9 questions in Hindi (4 blocking; only S11 applies the limit of 6). No line shows grams: utensil sizes come from S12, S15 and S17. The stored copy still has the old labels. How it works: `docs/reference.md`, "Issues 20 to 23"; the live run itself: "S08 live run".

0. S10 step 1: "Exact next step", item 0. Items 1 and 4 below were deployed by the user with S09; item 3 is this same split test. Items 2 and the phone checks in 4 are not recorded as done.

1. `sam build` and deploy: new API permissions and methods, audio function (900 s, 10 GB temp), state machine with a Map state, new `raw/` extensions.
2. One live run of a recorded 2-part recipe: the `complete` route creates the object, the pipeline starts, `DELETE .../parts/last` and `DELETE /recipes/{id}` leave nothing in S3 or DynamoDB.
3. One live run of a whole upload of about 12 minutes (about 12 min of Transcribe, $0.07): the Map state runs 2 pieces, the overlap words are dropped, `offset_seconds` is right. The Map state definition has only been checked by `tests/unit/test_part_state_machine.py`, never run.
4. Build the site with `python scripts/build_web.py --api-url <ApiUrl>` (asks the user first, it is a `scripts/` file), upload `dist/web` to the site bucket, set `SiteOrigin` to the CloudFront URL. Phone checks: wake lock, screen lock and background mid-upload, a 10 minute part, a slow uplink, airplane mode in the middle of a chunk and a reload, picking the same file again. P5 (10 minute recording, screen on), the browser PUT from CloudFront to S3 reads the `ETag` header (S3 CORS exposes it; set `SiteOrigin` to the CloudFront URL).

Deploy command and stack outputs: `docs/reference.md`, "Deploy".

| Session | Date | Model | Result | Notes |
| --- | --- | --- | --- | --- |
| S10 step 1 | 2026-12-19 | Opus 5.5 | review | S09 fixes A to E with tests, stopped at the user's gate. No git, no AWS |
| Live run 2 | 2026-12-19 | user | done | The same 6 minute whole upload after the live run 1 fixes: `finish_requested` true, the cumin came back suspect with no stored amount, conditions saved as `only_if` |
| Live run 1 fixes | 2026-12-19 | Opus | review | Fixes 1 to 8 with tests. No git, no AWS |
| Live run 1 analysis | 2026-12-19 | Opus | review | Six minute upload, rule labeller. Breakdown, causes and fixes proposed; fixture and `test_live_run1.py` added. No code changed, no git |
| S09 | 2026-12-19 | Sonnet | partial | API routes, whole upload split and Map state, resume route, `web/` (gate, questions, record, upload, resume, failure handling), `scripts/build_web.py`. No git (not even read-only), AWS or sam |
| Wording decisions | 2026-12-19 | Opus | review | "Nahi" leads to the real amount, pans by her sentence, utensil grammar, third title shape. No git, AWS or sam |
| Issues 20 to 23 | 2026-12-19 | Opus | review | Title, servings, replaced lines, question wording. No git, AWS or sam (user's instruction) |
| S08 deploy | 2026-12-19 | Opus | done | S07 and S08 code on all 7 Lambdas, settings unchanged, one live run passed |
| S08 | 2026-12-19 | Opus | done | Rule tables, grams engine, vessel links, size statements. No git, AWS or sam (user's instruction) |
| S07 | 2026-12-18 | Opus | done | Time tags, pans, done moments |
| S06 | 2026-12-18 | Sonnet | partial | Line builder, `LINE#` writer, deploy with Labeller=rules, live run 34 s, 27 lines. Not committed |
| Earlier | 2026-12-16 to 18 | Opus, Sonnet | | S00 to S05 and the vocabulary review: `docs/reference.md` and `TASK.md` |

- S10 step 1 (2026-12-19): `.venv/Scripts/python.exe -m pytest tests/unit -o addopts=""`: **2073 passed, 6 xfailed**. Node tests 52 of 52. `ruff check backend tests scripts` clean. The new tests failed on the old code first. Not run live.
- Live run 1 fixes (2026-12-19): `.venv/Scripts/python.exe -m pytest tests/unit -o addopts=""`: **2063 passed, 6 xfailed** (5 in `test_live_run1.py`, 1 pictures). Planted errors **172 of 172**. Eval 27 right, 0 wrong, 3 abstained, 0 invented. Node tests 41 of 41. `ruff check backend tests scripts` clean. Not run live.
- Live run 1 fixture (2026-12-19): `.venv/Scripts/python.exe -m pytest tests/unit -o addopts=""`: **1955 passed, 9 xfailed** (8 new strict xfails in `test_live_run1.py`, each with its reason). Planted errors and eval unchanged.
- S09 (2026-12-19): `.venv/Scripts/python.exe -m pytest tests/unit -o addopts=""`: **1947 passed, 1 xfailed** (87 in `test_uploads.py`, 19 in `test_web.py` which also runs the 33 node tests in `tests/web/`). Planted errors 172 of 172. Labeller eval: 0 wrong, 0 invented. `ruff check backend tests scripts` clean. Not run live.
- Wording decisions (2026-12-19): `.venv/Scripts/python.exe -m pytest tests/unit -o addopts=""`: **1833 passed, 1 xfailed** (pictures, S13). Planted errors **171 of 171**. Labeller eval (rules, all 30): 27 right, 0 wrong, 3 abstained, 0 invented (unchanged). `ruff check backend tests scripts` clean. Not run live. Before it, issues 20 to 23: 1724 passed, planted 158 of 158.
- Earlier results: `docs/reference.md`, "Earlier test results".

## S10 steps 2 to 5: finish pipeline (2026-12-19, Opus 5.5)

| Path | What it is |
| --- | --- |
| `backend/andaaz/finishing.py` | `FinishStarter.try_start`: the one conditional move `recording` to `processing`, then the run `<recipe>-<attempt>`. `recipe_status`: no progress for 60 minutes shows as failed |
| `backend/andaaz/partretry.py` | Retry of a failed part, at most 2, from what is saved (a saved transcript is used again, so Transcribe is not paid twice) |
| `backend/functions/start_finish`, `join`, `build` | The three new Lambdas. `start_finish` is the last step of every part run |
| `backend/statemachines/finish.asl.json` | Join, Build, `AgentNotBuiltYet` (a Pass state that says so, until S11), ReadyForReview; every error goes to `finish_failed` |
| `backend/andaaz/saved_parts.py` | Reads the parts back. `LABELS_VERSION` 2: labels saved without it are made again from the saved segments, by the rules |
| `backend/andaaz/join.py` | Links across parts. Rules: a cue with no verb of its own, and a correction with one item, each only at the start of a part and only to the part right before it. Anything not understood in between stops it |
| `backend/andaaz/phases.py`, `checker/phases.py` | The plan and its 11 rules |
| `backend/andaaz/durations.py` | "In her recording" times: inside a part, or between pieces of one upload; none when edited |
| `backend/andaaz/draft.py` | One recipe from all parts. A label that fails the whole check is taken out and its line asked about; a draft that still fails is not saved |
| `backend/andaaz/recipe_items.py` | `RecipeSaver`: changed items only, 10 at a time, waits 0.5 to 8 s when throttled, `META` last and conditional |
| `backend/andaaz/model_client.py` | Groq client (`MODEL_PROVIDER`, `MODEL_NAME`, key from SSM at run time) |
| `backend/andaaz/labeller_model.py`, `prompts/place_lines.md`, `schemas/place_lines.schema.json` | `rules_plus_model` |
| `tests/eval/model_compare.py`, `live_run1_key.json`, `scripts/record_model_answers.py` | The model comparison: recorder (run by the user), answer key, offline score |
| Items | `PHASE#01`, `STEP#001`, `QUESTION#001`, `VESSEL#A`, `LINE#1001`; `drafts/<recipe>/draft.json` (private, kept) |
| META (new fields) | `finish_attempt`, `finish_started_at`, `missing_parts`, `finish_failure`, `title`, `servings`, `draft_key`, `question_count` |
| PART item (new fields) | `retries`, `left_out`, `progress_at` |
| API routes | `POST /recipes/{id}/parts/{n}/retry`, `POST .../leave-out` |

Model limits (Groq's docs, checked 2026-12-19, free tier, per organisation and model): 10 requests a minute (the user's note said about 30), 100 a day, 8,000 tokens a minute, 200,000 a day. Live run 1 (6 minutes) needs 6 labelling requests, so about 16 such parts a day. The wait is at most 480 s for labelling, 150 s for the join, 60 s for the second opinion; then the rules stand alone.

What a model may say about a line: add, cook, prep, cue or talk, with word positions only. Code refuses it when she says not, corrects, forgot, is unsure, talks of another time or sets a condition, when food or an amount would be called talk, or when any checker rule fails. A refused line becomes a question. In the join only `cue` and `correction` links are used; `forgot`, `promise_kept` and `same_pan` answers are ignored.

Drafts built offline from the fixtures, no check failing: live run 1: 50 lines, 4 phases, 33 steps, 19 questions (5 blocking). Dal and tadka: 4 phases (cooker, chhoti kadhai, tawa meanwhile, cooker), 6 steps. Two parts: 2 phases, 7 steps. Part 1 (matar pulao): 3 phases, 9 steps, 9 questions.

## S11 gate 1: the agent (2026-12-20, Opus 5.5)

| Path | What it is |
| --- | --- |
| `backend/prompts/agent.md`, `agent_replies.md` | The two prompts. Their examples are checked against the tool contracts by a test |
| `backend/schemas/agent_tools.json` | All tool contracts. `offered`: `first_run`, `reply_run`, `code` (only our code calls it), `later` (raises "not built yet", with the session) |
| `backend/andaaz/agent/tools.py` | `RecipeNow` (one recipe with her answers), `Toolbox` (every tool) |
| `backend/andaaz/agent/brief.py` | What the model is told at the start, at most 7,000 characters (about 3,000 tokens) |
| `backend/andaaz/agent/groq.py`, `run.py` | The Strands model class over `model_client.py`; `choose_questions` and `match_replies`, which never raise |
| `backend/andaaz/question_plan.py` | The code's own choice (`choose`) and reading the model's (`read_plan`) |
| `backend/andaaz/answers.py` | Her answers by question key, and what each kind changes |
| `backend/andaaz/cook_memory.py` | Kitchen set, dictionary and what she taught: `UTENSIL#{id}`, `DICT#{word}`, `PROFILE.learned` |
| `backend/andaaz/utensil_links.py` | Which of her utensils is behind each "katori", by her names |
| `backend/andaaz/cooks_tips.py` | The two fixed tip kinds |
| `layers/strands/requirements.txt`, `scripts/fetch_strands_layer.py` | Pinned list; fetch Linux wheels for the architecture in `template.yaml`, then check (`--check` only checks). `layers/strands/python/` is gitignored |

Question key: `kind|place or recipe|about`, for example `forgot_where|P1S6|जीरा`. Numbers change when the draft is built again, keys do not.

Measured on live run 1 (156 lines, 19 questions) with the model's tokenizer: prompt 773 tokens, tools 381, brief 1,233. One request with a full brief and 1,500 tokens of answer is about 5,700, under 8,000 a minute; a second one in the same minute may have to wait.

Found while testing: grams were worked out with her confirmed utensil but checked without it, so a correct tap was refused. Fixed in `draft._grams`. The layer check found `.exe` launchers that pip writes on Windows; the fetch removes `bin/`.

## S11 gate 2: guardrails and wiring (2026-12-20, Opus 5.5)

| Path | What it is |
| --- | --- |
| `backend/functions/agent/app.py` | The agent Lambda. Jobs: `choose` (after Build, before review) and `apply` (after an answer) |
| `backend/andaaz/review_store.py` | `PLAN`, `ANSWER#{key}`, the request count, the lease |
| `backend/andaaz/agent/budget.py` | 3 and 2 requests a run, 6 a recipe |
| `backend/andaaz/checker/provenance.py` | Every number has a source. Last check of every build |
| `backend/statemachines/finish.asl.json` | Join, Build, Agent, ReadyForReview. An error in Agent goes on to review; it is never tried again |
| Items (new) | `PLAN`, `ANSWER#{key}`, `TIP#nnn`; `drafts/<recipe>/parts.json` |
| META (new fields) | `answers_version`, `applied_version`, `apply_owner`, `apply_until`, `agent_requests`, `agent_status` (`not_asked`, `not_needed`, `ok`, `no_plan`, `unavailable`) |
| API route | `POST /recipes/{id}/answers` with `question` and one of `tapped`, `typed`, `skipped: true`. 202 with `saved`, `version`, `applying`. Errors: 400 `invalid_answer`, `answer_does_not_fit`; 404 `question_not_found`; 409 `recipe_not_in_review`, `try_again` |
| `GET /recipes/{id}` (new fields) | `answers_saved`, `answers_applied` |

Question priorities: 1 safety, 2 main amount, 3 blocking, 4 normal, 5 optional (`view.Priority`).

## Moved from PROJECT_CONTEXT, 2026-12-20 (decisions still apply)

- 1. **Done:** `two_tap_measure.html` allows Mark point only at tilt 30 to 45 degrees and distance 20 to 30 cm, and records both with each reading. Built and tested with a fake WebXR session; not yet tried on a phone.
- 6. **S11, now:** waits for the user's answers to the design questions of 2026-12-20, then gate 1 (prompt, tools, contracts). No live Groq calls, no deploys. replace `AgentNotBuiltYet` in `finish.asl.json`. `QUESTION#` items are saved in the order to ask; cap at 6 (target 3), safety first. Store her answers in `CheckSettings` (`sensitive_answers`, `texture_answers`, `plain_weight_confirmed`, `title_answer`, `servings_answer`) and run `draft.build_draft` again. A skip or "nahi, badlo" confirms nothing. The model is the setting `AgentModel`.
- | Runbook | 2026-12-19 | Sonnet 5.5 | review | `docs/deploy-runbook.md`, `samconfig.toml` parameters, DEV BUILD banner, key-file skip. S10 step 6 and the order change (`TASK.md`) are in "Earlier". No git, no AWS |
- | S10 steps 2 to 5 | 2026-12-19 | Opus 5.5 | review | Finish trigger, join, phases and steps, build and save, Groq client. Stopped at the gate. No git, no AWS, no model calls |
- | Remove | A failed part has no Remove of its own (the server cannot remove one sent part); the whole-recording button says "पूरी रिकॉर्डिंग हटाएँ" and asks first; an unsent local part is removed alone |
- | Page API | `GET /recipes/{id}` gives `model` (`off`, `on`, `rules_only`) and per-part `no_speech`; `GET /cooks/{id}/kitchen-set` gives `model_setting`. Notice shown unless `off`. Never run on the deployed stack |
- | S10 | Servings she tapped that differ from her words: nothing saved, she is asked (both choices, none pre-filled) |
- | S10 | Unplaced lines become questions only with `rules_plus_model`, and only if refused by a check or if they may hold an ingredient; plain talk stays on "We didn't understand" |
- | Order | AR (S17) first after S10; S12 split in S12a (setup, storage, API) and S12b (review, publish, CLAUDE.md trim). S17 sends nothing to the API until S12a | User, 2026-12-19 |
- **Before S17, 2026-12-19:** `.venv/Scripts/python.exe -m pytest tests/unit -o addopts="" -q`: **2351 passed, 6 xfailed** (5 live-run-1 rule gaps, 1 pictures test for S13). `node --test tests/web/*.test.mjs`: **83 of 83**. Planted errors 189 of 189. Rules eval: 27 right, 0 wrong, 0 invented. `ruff check backend tests scripts`: clean. P7 pages: desktop Chrome with a fake WebXR session only. Earlier: `docs/reference.md`.
- | Runbook | `tests/eval/live_run1_key.json` is local only (gitignored); its tests skip when it is missing, and step 8 waits for the user to review it | User, 2026-12-19 |
- | Runbook | The dev build carries a red DEV BUILD banner on every screen and must be swapped back for the normal build after steps 6, 7 and 10 of `docs/deploy-runbook.md` (required STOP: SWAP) | User, 2026-12-19 |

- **S17 gate 1, 2026-12-19:** `.venv/Scripts/python.exe -m pytest tests/unit -o addopts="" -q`: **2367 passed, 6 xfailed**. `node --test tests/web/*.test.mjs`: **117 of 117** (34 new in `ar.test.mjs`). `ruff`: clean.

## S15 gate 1: the palm ratio (2026-12-20, Opus 5.5)

| Path | What it is |
| --- | --- |
| `docs/palm-input.md` | What S14 must hand over. Its example is read by a test |
| `backend/andaaz/palm_input.py` | The same as code: `frame_from_plain` refuses anything else, also a size in cm |
| `backend/andaaz/palm_geometry.py` | Rim from the cone of its oval (exact at any angle), palm from three points, turned-hand correction |
| `backend/andaaz/palm.py` | `learn_shape`, `read_clip`, `width_from_known`, every limit and allowance at the top |
| `tests/unit/palm_synthetic.py`, `palm_cases.py` | Made-up hands, katoris and phones. The drawing imports nothing of ours |
| `tests/eval/palm_synthetic_run.py` | The report: sized, refused, missed |

- **Her palm is never stored in cm.** What is learned is "her katori of known width is so many of her palms". No known katori of hers, no size. The 3D points of the hand model are made for a typical hand: only their directions are read (tested).
- **Her hand is nearer to the phone than the rim,** so it looks too big, up to about 15 percent at 25 cm. Taken out with how far the fingertips on the rim are behind the knuckles, when the usual grip shows. When it does not (thumb hidden, katori resting in her palm): a wider ratio, and never a width.
- **Changed from the design:** her face-on shape comes from the flattest frames by the 3D points, not from the largest width over length, which came out about 2 percent too large on average, up to 7.
- **Allowances, provisional:** points and rim 3 percent, her palm's shape 2 percent plus the tilt left over (3D points wrong by 10 degrees), knuckles against the rim 0.3 palm widths (1.0 without the usual grip), focal length 0.65 to 1.05 of the longer side when the file does not say. Inside a clip they add up; between two clips the separate ones meet as the root of their squares. No ratio past 20 percent each way, no width past 25.
- **Two faults found by made-up cases that missed, fixed at the cause:** points the hand model makes up outside the picture, and her palm's shape learned for one focal length only. After them, errors of the shape were added to the range.
- **Result, 3600 new cases:** 980 sized, 2620 refused, 0 missed. Hands turned past 60, tipped past 35 or never face-on: all 1200 refused. With the hand model twice as wrong as assumed: still 0 of 800 missed; three times: 5 of 800. These mistakes are Claude's guess at MediaPipe's, so only P6 says how good it is.

## Moved from PROJECT_CONTEXT in S15 (2026-12-20, all still apply)

- 45. **S17 core limits:** wide shallow vessels (plate, flared bowl) and round bowls above about 40 degrees hide their wall: refused (`wall_hidden`). Spoons: range about 6 times wide. Assumed, to check on the phone: AR's level within 1.1 degrees, focus from 15 cm. About 40 ms a frame on the laptop, so the phone needs a worker.
- Done: P3 (Lambda limit 10, so no reserved concurrency and no more than 10 in parallel), P4 (`hi-IN` Transcribe, mean confidence 0.853). Not recorded as done: P1 CLI tools, P5 ten minute recording, P6 palm photos, P7 AR phone tests (`docs/p7-checklist.md`; **results not received**: the S17 opening message of 2026-12-19 had every P7 field blank, so neither a pass nor a fail is recorded. S17 gate 1 needs no phone; gate 2, the live capture, waits for them), P8 real clips and demo recipe. P2 (Nova) is not needed while Groq is used.
- 6. Site and phone checks from S09: build with `scripts/build_web.py --api-url <ApiUrl>`, upload `dist/web`, set `SiteOrigin`. Wake lock, screen lock and background mid-upload, a 10 minute part (P5), slow uplink, airplane mode mid-chunk and a reload, picking the same file again, `ETag` readable from CloudFront.
- 46. **S11:** how well the real model chooses is not known (hand-written answers only). Strands has not run on Lambda. `prep_never_added` and `promise_kept` answers stay a note and do not move the ingredient.
- 39. **Several dishes in one recording:** the same cooker used for rice, dal and chana stays one pan and one phase, because she never says it was emptied (live run 1). Order and amounts are right, the split is not.
- 43. **`rules_only` means every model step that was asked fell back to rules** (a part with `model_partly` still counts as `on`). A model second opinion that fails is not recorded, so it never shows as `rules_only`.
- 14, 15b, 19, 33. Rule labeller limits: 107 of 156 lines of live run 1 unplaced; no pan letter for "इसमें"; some size lines, participles and forgot phrasings.
- 5. **S16:** lines through `lines.lines_for_card`, amounts through `lines.amount_for_card`, scaling through `servings.scaled`, textures through `texture.texture_for_card`; show `Line.only_if` next to the add.
- 42. **The Hindi of the finish screens is mine, not approved (review skipped by the user for now):** the approved wording was not in the repository (`web/js/strings.js`, "After Finish"; `modelNotice` is approved). The user to read it. `watchAudioCheck` in `web/js/watch.js` is no longer used by the page (kept with its tests).
- 31. Transcribe turns some fractions into whole numbers. A wrong number that looks normal is still unseen.
- 4. Split test: about 12 minutes as one file, ख़त्म after the split (about $0.07). Expect 2 `PART#` items, both `checked`, then `status` `processing` and after it `review`, with `PHASE#`, `STEP#`, `QUESTION#` items and `drafts/<recipe>/draft.json`.
- | S11 | **Question order** (user, 2026-12-20): safety, unclear amounts of main ingredients, the rest; unclear amounts may fill up to 6. The model's plan is refused over 6, or without a must-ask question. 20 tool calls a run, 6 agent requests a recipe |

## S15 gate 2: which katori is it? (2026-12-20, Opus 5.5)

| Path | What it is |
| --- | --- |
| `backend/andaaz/palm_match.py` | `match`: sure, unsure or no_match. `guess_by_order` for her first video |
| `backend/andaaz/kitchen_set.py` | `with_palm` joins that with the link by her words (table at the top of the file). New states `by_palm`, `another`; `KitchenVessel.width_cm` |
| `backend/andaaz/utensil_links.py` | `Held` (a reading for one line), `group(..., held, learned)`, the question and why it is asked, `taught` |
| `backend/andaaz/cook_memory.py` | `Learned.palms` under `PROFILE.learned`: replaced as a whole when she changes an answer, so a mis-tap is forgotten |
| `backend/andaaz/agent/tools.py` | `compare_to_kitchen_set` takes a ratio as a range with its doubts, never one number; `RecipeNow.held` |
| `tests/unit/palm_kitchens.py`, `tests/eval/palm_identify_run.py` | Made-up cooks, kitchens and videos, and the report |

- **Sure** needs every other katori of that kind ruled out, and the reading well inside the error allowed (`FITS_WELL`, half of it). One never seen in her hand and without an AR width cannot be ruled out, so it is never sure then.
- **A name her hand contradicts** ("badi katori", but as wide as choti) is asked with a neutral text, nothing pre-filled, and gives no grams until she taps.
- **Nothing reaches the cook yet:** `held` is empty until S14 measures frames, and her kitchen set until S12a.
- **Result** (share of 900 videos each, one in six with the katori resting in her palm):

| Katoris | Right | Wrong | Unsure | No reading | With AR sizes and one seen: right, wrong |
| --- | --- | --- | --- | --- | --- |
| 30 percent apart | 57 | 0 | 10 | 32 | 32, 0 |
| 20 percent | 36 | 0 | 30 | 33 | 13, 0 |
| 10 percent | 2 | 0 | 68 | 31 | 0, 0 |
| 5 percent | 0 | 0 | 67 | 33 | 0, 0 |

- Resting in her palm: 81 to 87 percent gave no reading, 0 wrong. Hand model twice as wrong: 0 of 900 wrong.
- A katori that was never set up: 0, 11, 77 and 4 of 900 taken for one of hers at 30, 20, 10 and 5 percent from the others; 51 of 75 when just as wide as one of hers.

## Moved from PROJECT_CONTEXT, S15 gate 2 (all still apply)

- 5. A 2-part recording, and a failing one (a non-audio file): retry, go on without it, Finish. `DELETE /recipes/{id}` must leave nothing in S3 or DynamoDB.
- 11, 28, 30. Slow uplink not tried for real; minutes are the browser's claim until measured; resuming needs the same phone and browser.
- 35. S10 step 1 fixes not run live. A run with a failed piece ends green: look at the `PART#` item.
- **S11 gate 2, 2026-12-20:** the pytest command below: **2580 passed, 6 xfailed**. `ruff`: clean. Strands layer check: 41 packages, Linux x86_64, no problems. `node --test`: 117 of 117. `sam validate` not run (the user's step).

## S15 gate 3: the P6 photo harness (2026-12-20, Opus 5.5)

| Path | What it is |
| --- | --- |
| `docs/p6-checklist.md` | For the user: katoris, pen dots, 55 photos, names, marking, pass and fail |
| `tests/eval/p6_photos.py` | `mark` (a window), `score` (MediaPipe, then `report.txt`), `drawn` (a trial without photos) |
| `tests/eval/p6_score.py` | Pure Python: what is true, MediaPipe's errors, the report. Tested by `tests/unit/test_p6_score.py` |
| `tests/eval/p6_drawn.py` | Draws hands that MediaPipe can find, with the truth |
| `local/p6/` (ignored by git) | Its own environment, the hand model, photos, `hand.toml`, `marks.json`, `report.txt` |

- **Why pen dots:** the file name gives the rim only. Three dots and a ruler give, for each photo, the palm's true width in the picture, its true angles and its true height above the rim, so each allowance is tested by itself.
- **Three answers, not two:** within, OVER, or "not clear" when the ruler (1 mm) and the marks (0.5 percent of a palm) are not exact enough. A nearly flat hand is mostly "not clear" for angles, so the turned sets matter most.
- **An offset that is the same in every photo is taken out** (pen dot on the skin, MediaPipe's point in the joint): it cancels in the app too.
- **EXCEEDED** gives single photos and whole sets. Only a whole set breaks an allowance, because `palm.py` takes the middle of a set.
- At least 8 rim marks: with 6, one wrong click moved the width by 8 percent unnoticed; with 8 and the 1 percent check, at most 0.3.
- **MediaPipe versions** (Windows wheels searched for the reporting address): 0.10.21 and 0.10.30 have none, 0.10.35 and 1.5.0 do. 0.10.30 does not load on Windows. With 0.10.21 no network connection was seen while it ran.
- The errors in the `drawn` report are about drawn sausages and say nothing about a hand.


## Moved from PROJECT_CONTEXT, S12a (2026-12-20)

| S11 | 2026-12-20 | Opus 5.5 | approved | Gate 1: prompts, tools, answers, Strands layer. Gate 2: guardrails, order, agent Lambda, answer route. No git, no AWS, no model calls |
| S17 gate 1 | 2026-12-19 | Opus 5.5 | review | AR geometry core and tests. P7 results not received. No phone, no git, no AWS |
- **S15 gate 3, 2026-12-20:** `.venv/Scripts/python.exe -m pytest tests/unit -o addopts="" -q`: **2715 passed, 6 xfailed**. `ruff`: clean. `p6_photos.py drawn`: real MediaPipe on 35 drawn pictures, report written. Not run on any photo.
- Gate 2, `palm_identify_run.py 150`: **0 wrong picks** in 3600 made-up videos. Gate 1, `palm_synthetic_run.py 400`: 0 of 3600 ranges missed.

| S15 | **Her palm's shape comes from the flattest frames** by the 3D points, not from the design's largest width over length: that came out about 2 percent too large on average, up to 7 (approved 2026-12-20) |
| S15 | **Allowances in `palm.py` approved as provisional until P6** (2026-12-20). Hands tipped over 25 degrees stay skipped, to be decided after P6 |
| S15 | **A sure match by palm ratio links without asking and never gives grams:** that takes her tap or her own name for it, also for a katori she weighed (approved 2026-12-20). It teaches nothing. In her first video the order of sizes only pre-fills the question. Her tap always wins over her hand |
| S15 | **MediaPipe stays at 0.10.21:** newer versions send usage numbers to Google (not pictures). The P6 harness refuses them, S14 must do the same |

## S12d: the English recipe (2026-12-20, Sonnet 5.5, then Opus 5.5)

| Path | What it is |
| --- | --- |
| `backend/andaaz/rules/english_words.py` | 147 ingredient names, units, 55 verbs (219 forms), cues, conditions, cookware and manner words, 36 glue words |
| `backend/andaaz/english.py` | `step_facts` (what code read in a step, with `facts_hash`), `english_line`, `english_ingredient`, `fallback_step` |
| `backend/andaaz/english_details.py` | Her conditions, qualifiers, "more", "let it" and "ya" (both choices), read word by word. What is not clear keeps the step in her words |
| `backend/andaaz/checker/translation.py` | `check_sentence(sentence, facts)`: the rules that broke, or an empty list |
| `backend/andaaz/translate.py` | `translate_draft` (code first, one batched request for 10 steps, one retry, at most 6 requests), `read_english`, `save_english`, `improve` |
| `backend/functions/translate/app.py` | The Translate step, between Agent and ReadyForReview |
| `backend/prompts/translate.md`, `backend/schemas/translate.schema.json` | The request |
| `tests/eval/planted_errors/translation.json` | Her steps, true sentences, one planted error per rule |
| `scripts/record_translations.py` | The real model on live run 1, from the laptop: at most 6 requests, saved beside the other recorded answers (not in git) |
| `tests/eval/translation_pass_rate.py` | The ceiling, no model. Live run 1 is counted only where its local files are |

**Saved on each `STEP#` item, field `english`:** `text`, `by` (`model` or `rules`), `hash`, `tried` (a model passed or failed its retry: not asked again while the facts are the same), `names_not_translated`, `names_asked`, and `guesses` (her word -> a table name, for her to tap, never in the text). It is not in `draft.json`. `META`: `translate_status`, `english_title`.

**API:** `POST /recipes/{id}/english-title` `{"title": "..."}`, edit token, in review, at most 100 characters, empty takes it away. `GET /recipes/{id}` returns `english_title`.

**For S12b:** show `names_not_translated` with a text box (saved through the dictionary route), show a guess only as something to tap, and start an apply run after a dictionary change. **For S16:** show `english.text`; with `by: rules` it already holds her quoted sentence.

## Moved from PROJECT_CONTEXT in S12d (2026-12-20, all still apply)

| | |
| --- | --- |
| S12a gates 1 and 2 | 2026-12-20 | Sonnet 5.5 | approved, partial | Cook-token API (`kitchen_api.py`), utensils, AR result route, weighing of any measure, pictures, dictionary; setup page `web/setup/`, real gate. Then the English plan (no code). No AWS, no Groq, no phone |
| S15 gates 1 to 3 | 2026-12-20 | Opus 5.5 | approved, partial | Palm geometry; matching and the agent tool; P6 checklist and harness. No photos, no AWS, no model calls |
| S11 | **Question order** (user, 2026-12-20): safety, unclear amounts of main ingredients, the rest. At most 6; 20 tool calls a run, 6 agent requests a recipe. In the reference |
| S11 | **Agent model is its own setting, `AgentModel`, default `openai/gpt-oss-120b`** (user, 2026-12-20). The labeller's placeholder is now `qwen/qwen3.8-27b`, so the two do not share a limit; if `model_compare.py` picks gpt-oss-120b for the labeller, they do again. The vision tools raise "not built yet" until S13 and S14. |
| S12a | **Cook token** (user, 2026-12-20): her kitchen and dictionary routes need a token of her own, handed out once at `POST /cooks/{id}/claim`, only its hash kept; the cook id alone gives a count. Any measure (katori, spoon, glass, cup, ladle) may be weighed, level only. A kind changes only while it has no size. An AR range under a 1.2 spread is refused |
| Live run 1 | Over 4 spoons of spice or salt, and a digit "1" before her units: blocking questions with no stored value. "2.5 नहीं" is taken back. Conditions stay on the line |
| S10 | Retry a part at most 2 times, "go on without it" always there, never left out silently. Saving survives throttling. The edit token stays in the browser |
| Issues 20 to 23 | Title and servings are her words only, separate, never blocking; no general name. A replaced amount never reaches the card. No question type without approved wording |
| S15 | **Palm decisions** (shape from flattest frames, provisional allowances, a sure match links but never gives grams, MediaPipe 0.10.21): all still apply, in the reference, "Moved from PROJECT_CONTEXT, S12a" |
| S15 | **Order** (user, 2026-12-20): S15 now, then S12a, S12b, S13, S14, S16, S18; S17 gate 2 waits for P7. The katori is identified by palm ratio; she is asked, with context, only to confirm when it is not sure |

- **S12a gate 2, 2026-12-20:** `.venv/Scripts/python.exe -m pytest tests/unit -o addopts="" -q`: **2807 passed, 6 xfailed**. `node --test tests/web/*.test.mjs`: **133 of 133** (16 new in `setup.test.mjs`). `ruff`: clean. Gate 1 alone: 2797 passed (89 in `test_kitchen_api.py` after the weighing change).

| | |
| --- | --- |
| Live run 1 | Over 4 spoons of spice or salt, and a digit "1" before her units: blocking questions with no stored value. "2.5 नहीं" is taken back. Conditions stay on the line |
| S10 | **Groq replaces Bedrock** (user, 2026-12-19), one client, provider and model by setting. Off by default: `Labeller=rules`, `Joiner=rules`, `SecondOpinion=unsure`. `bedrock` settings still raise "not built". The rules are never overruled: the model sees only lines they left, and a suggestion that fails a check becomes a question. No model, or a limit reached: rules only, the recipe goes on |
| Language | **English site and recipe** (user, 2026-12-20): only the recording is Hindi or Hinglish. Decisions A to F in `docs/english-plan.md` section 5: Translator on by default once S12d is tested; strict closed word set, pass rate reported before widening; unknown ingredient = her word plus a text box, the model may only point; title in her words plus an optional English one; privacy notice sentence fixed; **order S12c, S12d, S12b, S13, S16, S14, S18** (S16 needs S13, not S14). Recognition tables stay Hindi |
| S11 | **The agent is off by default** (`Agent=rules`); on, the privacy notice shows too. Code chooses first, the model may only replace the whole choice. At most 6 questions: extra ones are treated as skipped. The model never gets `publish`, only her tap. Own small Strands model class over `model_client.py`; Strands in its own layer, checked for Linux files (user, 2026-12-20) |

- 15. **AR error width, provisional:** 5 percent each way on width (`TRACKING_ERROR`, the narrow end of the design), 5 percent on shape, plus the wall (up to 1.5 mm steel, 5 mm cup, an assumption). Consequence: high over low is about 2 to 3, at best 1.7, and the card needs 1.22, so **an AR size alone never shows grams**. The user to decide.
- 49. **A katori she never set up, about as wide as one she did, is taken for that one** (64 to 68 percent of made-up cases within 5 percent of its width). The ratio cannot see it, so such a link gives no grams. Looks (S13) may help.
- 39. **Several dishes in one recording** share one cooker, so one pan and one phase: order and amounts are right, the split is not. In the reference.
- 38. **Which Groq model is better is not known.** No recorded answers exist. `ModelName` defaults to `qwen/qwen3.8-27b` only as a placeholder. The answer key (`tests/eval/live_run1_key.json`) was written by Claude and needs the user's eye.

| | |
| --- | --- |
| S12c | 2026-12-20 | Sonnet 5.5 | done | CLAUDE.md sections 2 and 8; `strings.js` English; `question_words.py` one `text`; `Button`, `Question`, `Issue` lose the Hindi and Hinglish pair; old saved questions readable; Devanagari tests. No AWS, no Groq |
| S10 | Retry a part at most 2 times, "go on without it" always there, never left out silently. Saving survives throttling. The edit token stays in the browser |
| S09 | A whole upload is cut into 5 to 10 minute pieces, each its own part. Failed uploads never trap her. The kitchen-set gate is a hard block. Recorded parts cut over at 14.5 minutes |
| S15 | **Palm decisions** (shape from flattest frames, provisional allowances, a sure match links but never gives grams, MediaPipe 0.10.21): all still apply, in the reference, "Moved from PROJECT_CONTEXT, S12a" |

- 8, 16. Hindi needs a native check, now only for what recognises her speech: the word tables in `backend/andaaz/rules/`, `vocabulary_cases.yaml`, `labeller_sentences.yaml` (30 unchecked), the labeller prompts and their examples (now also `place_lines.md`). "मात्रा" to be tried with real users.
- **Recover her cook token** (user, 2026-12-20): losing it (cleared browser storage, a new phone) loses her kitchen set, because only the hash is kept and a second claim is refused. A way back is not built.
- **Guess the utensil type from her photo** (S12a): the setup page pre-selects "katori" as a plain first pick, with no look at the picture. A real guess needs a vision model (decided with the user before S13).

## Moved from PROJECT_CONTEXT, after the translation runs (2026-12-20)

| | |
| --- | --- |
| S12d gates 1 and 2 | 2026-12-20 | Sonnet 5.5, then Opus 5.5 | built, partial | `english_words.py`, `english.py`, `checker/translation.py`, `translate.py`, the Translate step, the English title route. The first checker had holes and was rewritten the same day. No AWS, no Groq |
| S12d | **The proof strikes out what is proved:** an amount only together with its own ingredient, a time only with its unit; every other word must be a verb, cue or place she said, or one of 36 glue words. Also refused: a dropped amount, verb, cue, heat level, "not" or "if". Steps whose meaning code cannot settle ("daal do na", "itna", "thodi der", "cooker band karo") always stay in her words. A food name matches only whole: "nimbu ka achaar" is not lemon. Build saves the code's English first; a model's sentence replaces it only where the facts are unchanged |
| S12d | **After the first real run** (user, 2026-12-20): "again", "more", "also", "another" only where she said it ("aur" only after the thing and before the verb); a qualifier of hers must appear ("medium", "small kadhai", "a little"); her condition is translated by code, whole or not at all, and the sentence starts with it; one name for each thing; "let", "it", "wait", "pressure" only in fixed phrases. "Salt to taste" and then her own amount is one salt. What code cannot translate keeps the step in her words |
| S12d | **"Add" without a verb** (user, 2026-12-20): only for a line the rule labeller marked `verb_elided` with event add, and only over that ingredient. **`TranslatorModel` is `openai/gpt-oss-120b`, the same as the agent** (user, 2026-12-20), so with both on they share 100 requests a day: 6 and 6 for a recipe at most |

1. `sam validate --lint`, `sam build`, deploy. First `scripts/fetch_strands_layer.py`. New: 4 Lambdas, the Strands layer, the finish state machine, 7 parameters (the model settings, `Agent`, `AgentModel`). The template was checked only by `test_part_state_machine.py`.
3. **Model comparison:** `python scripts/record_model_answers.py --yes`, then `python tests/eval/model_compare.py` (offline). 12 Groq requests; her words of live run 1 go to Groq. Then set `ModelName`, and try `Labeller=rules_plus_model`.
6. Site and phone checks from S09 (build with `scripts/build_web.py --api-url <ApiUrl>`, upload `dist/web`, set `SiteOrigin`): the list is in the reference.
- 52. **Translator stays `rules`** (user, 2026-12-20). First real run on live run 1 (4 requests): the old checker passed all 30 sentences in the end, and the new one refuses 16 of them. The request now gives one name for each thing. **A second run waits for the user's go:** `python scripts/record_translations.py --yes`, 3 requests, at most 6.
- 53. **The checker cannot see** a true sentence in the wrong order, or a verb put on the wrong ingredient of a step with several. The one exception it does check: an "add" she did not say. Nor an amount that comes late ("chop tomato and add 1 tomato"), nor a pan, "more" or "or" that was left out.
- **S12c, 2026-12-20:** `.venv/Scripts/python.exe -m pytest tests/unit -o addopts="" -q`: **2816 passed, 6 xfailed**. `node --test tests/web/*.test.mjs`: **135 of 135**. `ruff`: clean.
- **S12d, 2026-12-20:** same commands: **3040 passed, 6 xfailed**; web **135 of 135** (not run again, no web change); `ruff` clean. Planted translation errors: **88 of 88 caught**, each by its own rule; 36 true sentences pass. `python tests/eval/translation_pass_rate.py` (no model, a ceiling): **51 of 55 saved steps (93 percent)** can be said at all, 30 of 33 in live run 1.
| | |
| --- | --- |
| Runbook | Deploy parameters live in `samconfig.toml` (gitignored, no secrets, `parameter_overrides`; `AlertEmail` is added by the user); never use `--parameter-overrides` on the command line | User, 2026-12-19 |

- 37. **Privacy:** with a model on, her spoken and typed words leave AWS Sydney for Groq, never audio or video. The notice says so (wording approved 2026-12-20; shown unless `off`), not deployed. S12b shows it on the review page too.
- 36. CLAUDE.md: two stale remarks about the agent's model (section 3 "model decided in S11", section 4 "Frame comparison and the agent"). For the S12b trim, with the user's agreement.
- **Visual design of the website** (user, 2026-12-19): deferred. The pages are unstyled on purpose; only the privacy notice, the status card and the flows must work. Never delete the notice.


## Moved from PROJECT_CONTEXT in S16 (2026-12-20), as it stood before the trim

### Exact next step

0. **Next: S16** (Sonnet, medium), then S14, S18. S13 is partial: its Left list is in `tasks/S13.md` (a real clip run, the 5-cue score, her clip at a sensitive pinch, a rebuild after pan votes). The S16 card reads `out/{id}/recipe.json` key `pictures` (each look cue: `evidence`, `card_words`, `done_frame`, `start_frame`, `visit_frames`, `clip`), `PICTURES` and `CLIP#` items, and `texture.texture_on_card`. The S12b screens (`web/review`, Publish button) and the CLAUDE.md trim are left in `tasks/S12.md`; the user decides when. **User: P6** (`docs/p6-checklist.md`), send `local/p6/report.txt`; a short Opus session then closes S15.
1. **User: deploy**, `docs/deploy-runbook.md` steps 0 to 4 (free; nothing in it has been run yet). Add `AlertEmail` to `samconfig.toml` first. Step 2 begins with `scripts/fetch_strands_layer.py`, which must print `good: ... Linux x86_64`. Keep `Agent=rules` and `Translator=rules`.
2. **User: P7** on the phone (`docs/p7-checklist.md`), and send the results.
3. **S17 (Opus, high) is paused at gate 1 until P7.** Then gate 2, the WebXR page, on the geometry core in `web/setup/ar/`. If P7 test 1 or 3 failed or raw camera access was false, stop and ask about the live part.
4. Later, each on the user's "go" (money or Groq): runbook steps 5 to 10. 6b closes S11's answer flow; 9 turns the models on, the agent only when the user decides.
5. **S16:** which functions the card must go through: in the reference.

### Deferred features

Never deleted: each stays listed until it is built.

- **Visual design of the website** (user, 2026-12-19): deferred; the pages are unstyled on purpose. Never delete the privacy notice.
- **Transfers in the rule labeller** (S07, D5): "tadka dal mein daal do" stays unplaced. `vessels.py` handles transfer labels; the model may not suggest them yet.
- **Her clip at a sensitive pinch** (S13): frames are cut, the 3 s clip is not.
- **Pan video votes take effect only at the next rebuild** (S13): the draft is not rebuilt right after the vote.
- **Position pan signal** (S07): still unavailable; it only ever pre-fills a tie.
- **Narrow her palm ratio over time** (user, 2026-12-20): combine sightings of a katori from more of her videos, so identification improves.
- **S12b screens** (user, 2026-12-20): `web/review`, the which-utensil and context cards, the Publish button, saving `Draft.utensils`, the CLAUDE.md trim. The API for them is built.
- **Recover her cook token** (user, 2026-12-20): losing it loses her kitchen set. A way back is not built.
- **Guess the utensil type from her photo** (S12a): "katori" is only a plain first pick. Needs a vision model.
- **Join links `forgot`, `promise_kept`, `same_pan`** (S10): a model's answer of these kinds is ignored; the line stays a question.

### Session log

| Session | Date | Model | Result | Notes |
| --- | --- | --- | --- | --- |
| S13 | 2026-12-20 | Sonnet 5.5 | built, partial | `andaaz/frames.py`, `pictures.py`, `picture_tools.py`, `vision.py`, `loops.py`, `pan_video.py`; `functions/clips`, `functions/loops`; states `Clips` (part) and `Loops` (finish). No AWS, no Groq |
| S12b backend, S12d | 2026-12-20 | Sonnet, Opus | built, partial | Review API, names box, publish; English tables, translation checker. Details: reference |
| Earlier | 2026-12-16 to 20 | Opus, Sonnet | | S00 to S11, S12a, S12c (English site), S15, S17 gate 1, live runs 1 and 2: `docs/reference.md`, "Live checks, session log" and "Moved from PROJECT_CONTEXT" |

### Decision log

In full, with reasons: `docs/reference.md`, the "Decisions ..." sections. All still apply. Read the row before changing that area.

| Session | Decision in short |
| --- | --- |
| S00 | No subagents, Sonnet default, costly commands ask, Claude never pushes. This file stays under 15 KB |
| S06 | Line numbers are `part * 1000 + n`, never renumbered after the join |
| S08 | Every size and gram value is a range; grams only when high over low is at most 1.1/0.9; change no width without the user. Corrections always block |
| S09 | A whole upload is cut into 5 to 10 minute pieces, each its own part. The kitchen-set gate is a hard block |
| Issues 20 to 23 | Title and servings are her words only, separate, never blocking; no general name. A replaced amount never reaches the card. No question type without approved wording |
| Wording | Never makes her feel she made a mistake. "Nahi" always leads to the real amount. Issue numbers are never reused |
| Live run 1 | Over 4 spoons of spice or salt, and a digit "1" before her units: blocking questions, no stored value. Conditions stay on the line |
| S10 | Retry a part at most 2 times, never left out silently. Saving survives throttling |
| S10 | **Groq replaces Bedrock** (user, 2026-12-19): one client, off by default. The rules are never overruled; a suggestion that fails a check becomes a question; without a model the recipe goes on |
| Runbook | Deploy parameters live in `samconfig.toml` (gitignored, no secrets); details in the reference |
| S10 page, runbook | Page API fields, DEV BUILD banner, the answer key file, Remove, tapped servings, unplaced lines: in the reference, "Moved from PROJECT_CONTEXT, 2026-12-20" |
| S11 | **The agent is off by default** (`Agent=rules`). Code chooses first, the model may only replace the whole choice; at most 6 questions; the model never gets `publish` |
| S11 | **Question order** (user, 2026-12-20): safety, unclear amounts of main ingredients, the rest. At most 6; 20 tool calls a run, 6 agent requests a recipe. In the reference |
| S11 | **Own setting `AgentModel`**, default `openai/gpt-oss-120b`; the labeller's placeholder is `qwen/qwen3.8-27b`, so they do not share a limit. The picture tools are built (S13); `measure_frame` raises "not built yet" until S14 |
| S13 | **`Vision` and `VisionModel` are their own settings**, off by default; default model `qwen/qwen3.8-27b` (Groq's vision page, 2026-12-20: images, 3 a request, JSON mode). Code picks the sharpest usable frame inside her confirmed moment when it is off, and says so. At most 2 comparison calls a cue, 3 frames a call; a failed or unsure model is "No picture", never a failed recipe. The clips step runs before the checker; frames are copied from `frames/` to `clips/` by the pictures step (Loops state, last before review). Her "aise" clip counts only with a clear frame; otherwise the question stays |
| S12a | **Cook token** for her kitchen and dictionary routes, handed out once, only its hash kept. Any measure may be weighed, level only. An AR range under a 1.2 spread is refused |
| Language | **English site and recipe** (user, 2026-12-20): decisions A to F in `docs/english-plan.md` section 5. Translator on by default once its pass rate is seen; no list is widened before that. Order: S12b, S13, S16, S14, S18 |
| S12d | **The proof strikes out what is proved**: every word must be hers or a glue word, nothing she said dropped. Unclear meanings stay in her words. Build saves the code's English first |
| S12d | **Rules from the real runs** (user, 2026-12-20): "again", "more", "also" only where she said it; her qualifiers and condition kept; one name per thing. In full: reference, "Moved from PROJECT_CONTEXT, after the translation runs" |
| S12b | **Publish is a job of the agent Lambda**: refuses on a failed check or a blocking question she left open; skipped or never asked questions are published in her words as `unconfirmed`. Details: reference |
| S12d | **"Add" without a verb** (user): only for a line marked `verb_elided` with event add. **`TranslatorModel` is the agent's model** (user), so they share 100 requests a day |
| S15 | **Palm decisions**: a sure match links but never gives grams; MediaPipe 0.10.21 (reference) |
| S15 | The katori is identified by palm ratio; she is asked only to confirm when it is not sure. S17 gate 2 waits for P7 |
| S10 | Steps show her sentences; no title or phase name is made up before S11. The save goes on where it stopped, and an older run can never write over a newer one |

### Open issues and questions for the user

Every number in full: `docs/reference.md`, "Open issues 1 to 35, in full". Numbers are never reused.

**For the user to decide**
- 1. If a separate list of "15 value-integrity requirements" exists, paste it.
- 8, 16. Hindi needs a native check: the word tables in `backend/andaaz/rules/` (now also `english_words.py`), the vocabulary and labeller sentences, the prompts' examples.
- 15. **AR error width is provisional**: an AR size alone has high over low of 1.7 to 3, so it **never shows grams**. The user to decide; full row in the reference, "Moved from PROJECT_CONTEXT in S12d".
- 48. **Palm ratio:** a width from the palm has high over low of about 1.5, so a volume of about 3.5: **it never shows grams**. P6 tests the allowances.
- 49. A katori she never set up, about as wide as one she did, is taken for that one, so such a link gives no grams (reference). Looks (S13) may help.
- 50. **MediaPipe 0.10.21 in the Lambda container** (S14) is not tried: it needs Python 3.12 or older and numpy below 2.
- 45. **S17 core limits** (hidden walls refused, wide spoon ranges, a phone needs a worker): in the reference.
- 36. CLAUDE.md has two stale remarks about the agent's model (sections 3 and 4): for the S12b trim, with the user's agreement.
- 37. **Privacy:** with a model on, her words leave AWS Sydney for Groq, never audio or video. The notice says so, not deployed. S12b shows it on the review page too.
- 38. Which Groq model is better is not known: no recorded answers. The answer key (`tests/eval/live_run1_key.json`) needs the user's eye.

**Limits and risks**
- 3, 4. Assumptions to weigh in S18: heap factors, weighed width, weight bands. The 15 percent katori threshold is gone: each reading has its own range (S15).
- 7. Digit words get almost no time in Transcribe: clips must start before the gap (S13).
- 9. The checker cannot catch a plausible but wrong label. True for model suggestions too.
- 10. State machine failure paths not verified live, in both machines.
- 11, 28, 30. Slow uplink not tried for real; minutes are the browser's claim until measured.
- 14, 15b, 19, 33. Rule labeller limits (107 of 156 lines of live run 1 unplaced): in the reference.
- 17. Assumed pans may put an item in the wrong pan until she changes it; grams never use them.
- 27. An amount she types gives no grams yet.
- 29. `raw/` is deleted after 7 days: the clips step now cuts her clips into `clips/` and the pictures step copies chosen frames there. `frames/` and `stages/` also expire, so the picture tools say "no pictures" for a recipe answered after a week; the kept copies stay.
- 31. Transcribe turns some fractions into whole numbers: a wrong but normal number is still unseen.
- 35. S10 step 1 fixes not run live.
- 39. Several dishes in one recording share one cooker, so one pan and one phase (reference).
- 40. **Groq's daily limit** (100 requests, per model, whole organisation): about 16 parts of 6 minutes a day, then rules only.
- 43. **`rules_only` means every model step that was asked fell back to rules.** Limits in the reference.
- 44. **Closed in S13:** the frame model is its own setting (`Vision`, `VisionModel`), off by default, default `qwen/qwen3.8-27b`.
- 54. **Privacy:** with `Vision=model`, her frames (stills of her kitchen, never sound) leave AWS Sydney for Groq. CLAUDE.md section 8 and the site notice say "never audio or video", so the notice and that line need the user's decision before `Vision` is turned on. Off, nothing leaves.
- 55. **The 5-cue score** (the agent's frame against the user's own pick) and a real portrait and HEVC clip run are not done: no ffmpeg on the dev machine. A frame with no steam, hand or ladle is judged by sharpness only when no model is on.
- 51. The English of `questionPeople` ("How many people is it for?") was not in the approved table; the user to read it.
- 52. **Translator stays `rules`.** Run 2: 28 of 30 passed. Left: the user runs the third (`python scripts/record_translations.py --yes`, at most 6 requests), reads the sentences, then decides. The request and checker changed after run 2 and are not tried on the real model.
- 53. **The checker cannot see** a true sentence in the wrong order, a verb on the wrong ingredient (except an "add" she did not say), bad grammar, or a left out pan or "more".
- 46. **S11:** how well the real model chooses is not known; Strands has not run on Lambda. Rest in the reference.
- 41. Merging up to 4 ingredients into one step is a guess; an unclear phase boundary is marked, not asked (no approved wording).

**Closed:** 42 (English wording approved, built by S12c), 20 to 23 (issues), 25, 26 (wording), 32 (live run 1 fixes, limits in the reference), 47 (notice names typed words), 34 (Finish not sent; S10 step 2 now moves the status).

### Test results

- **S13, 2026-12-20:** `.venv/Scripts/python.exe -m pytest tests/unit -o addopts="" -q`: **3144 passed, 5 xfailed** (about 60 new; the unbuilt-picture xfail is gone). `ruff check backend tests/unit`: clean. Web tests not run (no web change). `sam validate` not run. No real ffmpeg, AWS or Groq.
- **S12b backend, 2026-12-20:** `.venv/Scripts/python.exe -m pytest tests/unit -o addopts="" -q`: **3083 passed, 6 xfailed** (18 new). `ruff`: clean. Web tests not run (no web change).
- **S12d, 2026-12-20:** 3065 Python tests, 135 of 135 web tests. Planted translation errors: 100 of 100, 44 true sentences pass. `python tests/eval/translation_pass_rate.py` (no model, a ceiling): 51 of 55 saved steps.

## S14: the palm container (2026-12-20, Opus 5.5 medium; the plan asked for Sonnet)

**Built.** `backend/functions/palm/` (Dockerfile, `requirements.txt`, `app.py`, `measure.py`), `backend/andaaz/palm_frames.py`, `.dockerignore`, `PalmFunction` in `template.yaml` (container image, 2048 MB, 840 s, 10 GB disk), the `Palm` state in `finish.asl.json` between Join and Build, `measure_frame` in the agent's tools, `tests/palm/` (OpenCV and MediaPipe, run outside `tests/unit`), `tests/unit/test_palm_frames.py`, `tests/unit/test_palm_lambda.py`. How the record is filled: `docs/palm-input.md`, "How S14 fills it".

**The flow.** Palm reads the joined parts, builds the draft once (plain code) and takes every line whose amount is one of her bowls (katori, katora, cup; at most 12). For each: 8 frames in the 2 s before the utensil word. Plus 40 frames over the whole video. Each frame is cut by ffmpeg from `raw/` at its original size as a PNG on stdout (never saved), MediaPipe finds the hands, OpenCV the rim. `palm.learn_shape` and `palm.read_clip` (S15) turn the records into ranges; each becomes `Held(line_number, ratio)` on META (`palm_held`, `palm_attempt`, `palm_status`), and every record goes to `stages/{recipe}/palm.json`. Build, Loops, Translate and the agent read `palm_frames.held_from_meta(meta)`, which ignores readings of another attempt. Statuses: `ok`, `no_katori`, `audio_only`, `no_recording` (raw/ cleared), `failed` (with `palm_failure`); any failure leaves nothing held and Build goes on.

**Decisions (S14).**

| Decision | Reason |
| --- | --- |
| Palm runs before Build, from the joined parts, not after it | Lines do not depend on her hand, so Build needs no second run, and Build, Loops, Translate and the agent all see the same readings |
| Only bowls are measured (katori, katora, cup), not glass, spoon or ladle | The doc's grip (thumb and little finger on the rim) is how a bowl is held; a glass is held round its side, a spoon is far smaller than her knuckles |
| Frames are cut again from `raw/` at full size, not taken from the clips step | The clips step's frames are 480 pixels wide; the rim is fitted in original pixels (docs/palm-input.md) |
| `measure_frame` is a code tool (`offered: code`): the agent Lambda calls the palm Lambda (`PALM_FUNCTION`) | Raw positions mean nothing to a model and each call costs a request. It returns the record only, checked by `frame_from_plain` |
| The rim finder only refuses, never fills in: a frame with too little rim showing gets `rim: null` | A wrong rim is a wrong katori; a missing one only leaves fewer frames. `palm.py` needs 3 good frames |
| MediaPipe 0.10.21 with `--no-deps`; matplotlib kept (MediaPipe imports it at once); jax, jaxlib, sentencepiece, sounddevice left out; `opencv-contrib-python-headless` 4.11.0.86 in place of the GUI build | The Lambda image has no libGL; the left-out packages are never imported by the hand landmarker (checked in the container) |
| The hand model is downloaded at build time and the build stops on another SHA-256 | As `p6_photos.py` pins it |

**The rim finder (`measure.py`), all PROVISIONAL (open issue 59).** A square 8 palm widths across around the knuckles; her hands, fingers (0.4 palm thick), forearm (3 palms from the wrist, 1.3 wide) and every pixel of her own skin colour within 0.25 palm of her hands (sampled in Lab a-b from the middle of her palm in that frame, grown by 0.06 palm) are taken out. Canny limits come from the crop's own edges (95th percentile, at least 24). Ovals are fitted to the longest edge pieces and pairs of them, refitted 3 times to the edge pixels near them that run the same way (cosine at least 0.9). An oval counts if its long axis is 0.9 to 6 palm widths, short over long at least 0.45, its middle within 2.5 palm widths of the knuckles, at least 30% of its outline shows, 60% of that lies on an edge running the same way, in at least 5 of 8 pieces of the outline including two opposite ones. Of ovals around the same middle up to 1.1 times wider, the widest (the outside of the lip). It is fitted once more in original pixels and checked again. Blur: variance of the Laplacian over her hand scaled to a 64 pixel palm, sharp at 30 or more.

**Results.**
- Drawn pictures with known rims (`tests/palm/rim_pictures.py`: cloth and wood-coloured backgrounds, clutter, turned and flat rims, part under a cloth): long and short axes within 1 and 2 percent, middle within 1 percent; no rim without a katori or under a cloth; 12 random pictures: no rim more than 2 percent off.
- The drawn P6 hands of `p6_drawn.py` through the real MediaPipe: hands found in 31 of 35 (4 hands tipped 40 degrees were not); the sausage hands hide most of the rim, so 1 rim is found (1.8 percent off) and **no wrong one**. Earlier versions of the finder found wrong rims there (fingers, finger shadows, a forearm, a concentric shape 1.14 times wider); each led to one of the rules above.
- In the Linux container (`docker build`, Python 3.12.16 x86_64, numpy 1.26.4, OpenCV 4.11.0, MediaPipe 0.10.21, model SHA-256 checked): `tests/palm` 20 passed, 2 skipped (P6 photos). A video with a -90 degree display rotation came out upright (1080 by 1920) through the palm step's ffmpeg command; after H.264 compression that drawn rim was 2.7 percent off. Image 1.45 GB unpacked. `sam build PalmFunction` builds it.
- Not done: the user's P6 photos (the two skipped tests compare with `local/p6/marks.json`), a deployed run, the cost of a real cold start.

**Open issue 59.** The rim finder's limits, the blur limit (30) and `knuckles_visible` are Claude's, tested on drawn hands only. `knuckles_visible` sees a knuckle outside the picture or under her other hand, not one hidden by the katori itself (its P6 test is `xfail` until it does). A phone lower than about 27 degrees over the rim gives no rim. Change one only with the P6 results.

## S16 backend: the published recipe (2026-12-20)

- `out/{id}/recipe.json` is now card data only (`andaaz/published.py`, checked by `checker/card.py` before it is saved). It no longer holds `questions`, `tips`, `grams`, `english`, `pictures` or `vessels`: the file is public.
- Keys: `version`, `recipe_id`, `published_at`, `title` (her_words, english), `servings` (base, options), `before_you_start`, `phases` (loop, line_numbers, step_numbers, meanwhile_with), `lines` by number (ingredient, amount with grams and hint, utensil, sensitive, her_clip, scaled by factor), `steps` (text, her_words, line_numbers, cues with frames, watch_clip, seconds_in_her_recording, evidence), `waiting`, `not_understood`, `missing_parts`, `cooks_tips`, `unconfirmed`. Cook mode walks `steps`.
- Servings are worked out at publish: with a base, 1 to 12 and twice hers; without, 1x and 2x.
- For the screens: step sentences keep her 1x amounts (`amounts_in_text`), so at another scale the page must say so. A `target` with no frame and a bare "aisa" never reaches `cues`; it is in `waiting`.
- A loop is given to the phase whose lines it shows (part and time), because her answers can renumber phases after the loops are cut.
- A utensil is named only for a confirmed or by-palm link, never an assumed one.
- Clips: `Why.SENSITIVE` and `Why.UNCLEAR_AMOUNT` (misheard or not certain) give her clip, 3 to 6 s, CLIP# `purpose` the same words.

## SUI: design system, recipe card, home page (2026-12-20, Opus 5.5; the plan asked for Sonnet)

Run outside the roadmap order, on the user's prompt. Spec: `docs/design/ui-spec.md`. Plan: `tasks/SUI.md`.

**Built**
- `web/styles/tokens.css` (light and dark), `web/styles/base.css`. `web/style.css` (the cook's flow and setup) now uses the tokens.
- `web/recipe/`: `index.html`, `recipe.css`, `rules.js` (pure display rules), `card.js` (draws a card; also the home preview), `recipe.js` (loading, sticky phase loop and tabs, "Watch how she did it", timers, cook mode with a wake lock). `?id=demo-video`, `?id=demo-audio` or a 32-hex published id (`../out/{id}/recipe.json`).
- `web/fixtures/recipe-video.json`, `recipe-audio.json` (dal tadka), made by `tests/fixtures/ui/make_recipe_fixtures.py` from the backend's own number parser, English tables, `published._scaled` and `GramRange`. Placeholder clips and frames in `web/fixtures/clips/demo/` and `utensils/demo/` (21 files, 1.1 MB), made by `tests/fixtures/ui/make_media.sh`: the repository's static ffmpeg (`layers/ffmpeg/bin/ffmpeg`) run in the local `public.ecr.aws/lambda/python:3.12` image, because ffmpeg is not on this PC's PATH. A Windows font only draws the "Placeholder" labels into the pixels.
- `web/index.html` (home), `web/home.css`, `web/home.js` (preview drawn by `card.js` from the video fixture).
- `scripts/check_ui.py`, run by `tests/unit/test_ui.py`. `tests/web/recipe.test.mjs` (15 node tests of `rules.js`). Screenshots: `docs/design/screens/` (390 px, light and dark), taken by `tests/web/preview/screenshots.mjs` (headless Chrome over the DevTools protocol; Playwright is not installed).

**Decisions (with reasons)**
- The recipe JSON is the published card (`published.py`), not a second shape. SUI adds optional fields the page uses when present: `media {type, edited}`, `recorded_seconds`, `steps[].title`, `cues[].glossary`, `lines[].amount.unit_kind`, `phases[].pan_english`. Without them the page shows no length, "Step n", no general tip, her pan words, and guards fractions by the English text alone. S16 adds them to `published.py` (open issue 62).
- "Watch how she did it" plays the cue's `watch_clip` (her kept clip with sound), not her whole original from a start time: `raw/` is private and expires after 7 days.
- Accent `#c2571a` became `#ae501b`, dark `#f08a4b` became `#e4935f`: the mockup's were 76% and 85% saturated (over the 75% rule), and `#c2571a` is 4.0:1 on the page background (under AA). `--on-accent` is dark text in dark mode. `--approx` (`#3d6466`) gives gram ranges their own colour (rule 6). Contrast of 17 text pairs is tested in both themes.
- No web font is fetched or self-hosted: system stacks (Noto Sans Devanagari ships on Android; Noto Serif for the title only). `web/fonts/` stays empty until an open font is chosen.
- Home page: the S09 flow mounts in its upload area. The start screen offers "Upload all at once", "Upload in parts, in order" and, quieter, "Recording while you cook? Record in parts". The two questions come next, then the file screen (choose or drop, progress bars, Finish). The kitchen-set gate is unchanged (a hard block: without utensils the area shows the gate card). There is no `web/record/` page: S09 built recording into this same flow. A build without an API address (opened locally) shows "Upload is not connected yet" with the buttons disabled; the unit tests, which have no page address, still drive the real flow against the fake server.
- The recipe page reads `?id=` only, and fetches only a demo fixture or `../out/{32 hex}/recipe.json`; media keys open only under `clips/` and `utensils/`. Every other page still reads nothing from its address (S09 rule, test narrowed to that one file and that one key).
- A sensitive line at another scale shows her amount, "Her amount, for 4 people" and "Add a little, taste first", never a scaled number.

**Backend fixes found by the fixtures (each with a test)**
- Counts scale to whole items ("1 to 2 cloves", never "1 1/2"): `UnitKind.COUNT` moved to `servings.WHOLE_ONLY`. Under one item: "less than", no number.
- `published._grams` called `grams.shown()`, but `shown` is a property: publishing any line with grams raised TypeError. No test had published grams. Fixed.
- A scaled gram range is checked again after rounding outward (`card.shown_fits_the_card`): 172 to 188 g at 1/4 prints "about 40 to 50 g" (1.25), so no grams at that scale. Enforced in `published._scaled` and in `checker/card.py`.

**Not done here**
- Nothing deployed or uploaded. No live upload from the new home page (the flow is S09's, tested with the fake server). No phone run.
- Hindi in the fixtures needs a native check (open issues 8 and 16).

**Test results moved from PROJECT_CONTEXT in SUI (still true for their sessions)**
- **S16 backend, 2026-12-20:** `.venv/Scripts/python.exe -m pytest tests/unit -o addopts="" -q`: 3160 passed, 5 xfailed. `ruff check backend tests/unit`: clean (one finding in a new test file fixed afterwards, its 13 tests rerun). `sam validate --lint`: one finding, issue 56. Web tests not run (no web change). No AWS, Groq or real ffmpeg.
- **S13:** 3144 passed, 5 xfailed. **S12d:** 135 of 135 web tests; planted translation errors 100 of 100.

**Moved from PROJECT_CONTEXT in SUI, in full (still apply)**
- 60. **Fixed 2026-12-20, to confirm on the next change set:** the first deploy attempt failed with "Runtime, Handler, Layers cannot be present when PackageType is of type Image" (`PalmFunction`). SAM copies Globals into every function before `!Ref AWS::NoValue` is resolved, so `Runtime` moved out of `Globals` onto each of the 14 zip functions. `sam validate --lint` did not catch it (it passed before the fix too). Guarded by `tests/unit/test_template_runtimes.py`.
- 61. **Informal speech (garlic bread, live run on the S09 stack, recipe `0210bc6a...`, 41 s, 13 lines).** The rules placed 1 of 13: she uses the bare "tu" command (`डाल`, `निकाल इसको`), several actions in one breath, and opens with a verbless ingredient list. Rules added (marked (G) in `rules/labeller_words.py`): a Devanagari bare stem is a command (not Latin, not "got cooked" stems, not before a verb, an `ा` stem only before `इसको`); a repeated verb is one action; `मार` after an action word (`फोल्ड मार`, `कटिंग मार`); `निकाल`/`उतार` is a take-out step only with no ingredient named; ordinals are never an ingredient. Now 4 of 13, nothing failing the checker. **Still left, for the model** (`Labeller=rules_plus_model`): several actions in one line (5 lines) and the opening list (4 lines). Rough edges in her words: `अंडा फोड़` read as one ingredient (`फोड़` not in the tables), `चकमा` probably misheard. Fixture `tests/fixtures/garlic_bread/` (not in git, like live_run1), test `tests/unit/test_garlic_bread.py`. Try it: `scripts/try_labeller.py` (rules free; `--model --yes` sends the 9 left lines to Groq, 1 request). NATIVE CHECK NEEDED on the (G) entries.
Done: P3 (Lambda limit 10, so no reserved concurrency and at most 10 in parallel), P4 (`hi-IN` Transcribe, mean confidence 0.853). Not recorded as done: P1 CLI tools, P5 ten minute recording, P6 palm photos, P7 AR phone tests (**partial, 2026-12-20**: two-tap on a book 171.1 mm for 170 mm, a pass reading; a box's far corners 150.4 for 130 and a round container 182.9 for 150, both from tapping points off the table, not the phone. `camera-access` read false because the page asked for the wrong name `raw-camera-access`: fixed, to re-test. Distance gate taken off the two-tap page; new test 5 `tests/p7/move_back.html` checks AR's own move against a ruler. Still to send: 5 book readings, `camera-access`, tests 4 and 5, phone and versions), P8 real clips and demo recipe.
- 59. **Palm limits are provisional** (S14): the rim finder's limits, the blur limit and `knuckles_visible` are tested on drawn hands only. A knuckle hidden by the katori itself is not flagged; a phone under about 27 degrees over the rim gives no rim. P6 decides.
- 52. **Translator stays `rules`.** Run 2: 28 of 30. Left: the user runs the third (`python scripts/record_translations.py --yes`, at most 6 requests), reads, decides.
- **S14, 2026-12-20:** `.venv/Scripts/python.exe -m pytest tests/unit -o addopts="" -q`: 3203 passed, 5 xfailed. `tests/palm` (P6 venv, and inside the built image): 20 passed, 2 skipped (P6 photos). `ruff`: clean. `sam validate --lint`: valid. `sam build PalmFunction`: built. No AWS, Groq or deploy.

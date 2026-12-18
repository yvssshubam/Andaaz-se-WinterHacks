# PROJECT_CONTEXT.md: current state of Andaaz Se

Updated at the end of every session. A fresh session reads this after `CLAUDE.md` and before `TASK.md`, and continues from "Exact next step". File lists, contract field names, PART item fields, key numbers and older test results are in `docs/reference.md` (look up by section).

**Last updated:** S06 (partial), 2026-12-18
**Current phase:** Part pipeline deployed and run live in Sydney (stack `andaaz-se`) with the rule-based labeller (`Labeller=rules`) and `LINE#` items written by the check step. Bedrock is still blocked.

## Status at a glance

| Done | Partial | Next up |
| --- | --- | --- |
| S00, S02, S03, S04 | S01 (Bedrock check only), S05 (user's Hindi review), S06 (rules labeller, line builder and live run done; Bedrock labeller, eval, plain page, CLAUDE.md trim left) | user reviews the live run, commits |

## S06 live run (2026-12-18, Sonnet, user commits)

Line builder `backend/andaaz/lines.py` (one `Line` per item, carries `prep` and `prep_words`, label flags copied), writer `linestate.py`, check Lambda saves `LINE#` items and re-checks them with `check_lines` (a failure stops the part). `Line` has new fields `prep`, `prep_words`; `check_lines` fails a line that drops, retypes or mis-points prep words. Deployed (change set approved by the user, `Labeller=rules`). `python scripts/run_part.py local/preflight.wav --yes`: upload to `checked` in 34 s (audio 5, Transcribe 16, rest 13), 26 segments, 26 labels, 0 retries, 0 not understood, 2 questions (S13 misheard "35 कटोरी", S15 low confidence), 27 `LINE#1001` to `LINE#1027` in DynamoDB. Recipe `6cbe258b269e08a6b5b8a2f8a0c4ef88`. Cost about $0.004 (Transcribe only).

## S05 result and vocabulary review (2026-12-18, Opus)

No AWS, sam or git commands (user's instruction), so nothing is committed or deployed. Details of S05: `docs/reference.md`, "S05 result".

- S05: rule-based labeller wired in (`LABELLER` = rules | stub | bedrock), three prompts, 30-case eval, label flags `verb_elided` and `cue_sense_guessed`.
- **Vocabulary review** (after S05): 16 changes to the word tables and matching, each with a regression case in `tests/eval/vocabulary_cases.yaml` (all `hindi_checked: false`). Details: `docs/reference.md`, "Vocabulary review".
- **Eval:** before 26 right, 0 wrong, 4 abstained, 0 invented; **after 27 right, 0 wrong, 3 abstained, 0 invented** ("सर्व करते समय" now read as later).
- **Follow-up (approved by the user):** new item field `prep_words` (contract, schema, fixtures, prompt, eval yamls; checker rule `prep_words_describe`: positions exist, right before the name, no overlap with ingredient or amount, participle or हुआ/हुई/हुए). Participles with or without हुआ ("कटे टमाटर", "कटा हुआ प्याज") are prep words, not the name. Conditional adds ("अच्छा लगे तो", "पसंद हो तो", "चाहें तो", "मन हो तो", "ऑप्शनल") are taste cues with new flag `optional`; other conditions are unplaced. 7 planted errors added (82 of 82 caught). Vocabulary cases now 84. Eval unchanged at 27/0/3, 0 invented.

## Deferred features

Features postponed during the build. Never deleted: each stays listed until it is built.

None yet.

## Exact next step

0. **S06 left:** Bedrock labeller (blocked), eval run, plain page in `web/`, real P8 clip, CLAUDE.md trim.
1. **The user:** check the Hindi in `tests/eval/labeller_sentences.yaml` (set `hindi_checked: true` per case), `backend/andaaz/rules/labeller_words.py`, and the sentences in `tests/unit/test_labeller_rules.py` and `backend/prompts/labeller.md`. Record it here. Then commit the S05 work (suggested: `S05: rule labeller, prompts, eval`).
2. **S06** (Sonnet, medium): deploy with `Labeller=rules` (the default) and run `scripts/run_part.py local/preflight.wav --yes` (about $0.004) to see real labels; once Bedrock opens, build the Bedrock labeller behind `LABELLER=bedrock`, run `scripts/run_labeller_eval.py --labeller bedrock --yes` and compare with the rules result (26/30, 0 invented). The line builder should copy label flags into `Line.flags`.

Deploy command and stack outputs: `docs/reference.md`, "Deploy".

## Session log

| Session | Date | Model | Result | Notes |
| --- | --- | --- | --- | --- |
| S06 | 2026-12-18 | Sonnet | partial | Line builder, `LINE#` writer, deploy with Labeller=rules, live run 34 s, 27 lines. Not committed |
| Vocab | 2026-12-18 | Opus | done | Labeller vocabulary review: 16 changes, 69 regression cases, eval 26 to 27 right, 0 invented. Not committed |
| S05 | 2026-12-18 | Opus | partial | Rule-based labeller wired in, 3 prompts, eval 26/30 right and 0 invented. Only the Hindi review left. Not committed (no git this session) |
| S04 | 2026-12-17 | Sonnet | done | Part pipeline deployed and run live (33 s). Presigned-link bug fixed. CloudFront restored on 2026-12-18 |
| Earlier | 2026-12-16 to 17 | Opus | done | S00 planning files; S01 scaffold and API (partial: Bedrock check); S02 contracts and number parser; S03 checker and 74 planted errors |

## User prerequisites status

| Item | Status | Result |
| --- | --- | --- |
| P1 AWS account, CLI, SAM CLI, `python3` with `pytest` | not done | |
| P2 In-Region Nova Micro and Nova Lite in Sydney, plus prices | not done | Bedrock blocked until AWS verifies the account |
| P3 Lambda concurrency limit | done 2026-12-17 | Limit 10, so no reserved concurrency. More than 10 parallel Lambdas needs an increase request |
| P4 `hi-IN` Transcribe batch job | done 2026-12-17 | `local/preflight.wav` (TTS, 41.6 s): 105 words, mean confidence 0.853, saved as `tests/fixtures/transcribe_part01.json`. About $0.004. "35 कटोरी" is a real misheard-amount case |
| P5 10-minute Chrome recording, screen on | not done | |
| P6 Palm-ratio photos | not done | |
| P7 AR phone tests (gates S17) | not done | |
| P8 Real recipe clips and demo recipe | not done | |

## Decisions already fixed (from the corrected design docs)

Settled. Do not reopen them without the user.

- Budget: $200 credits, $20 monthly limit that pauses the project, working ceiling $10. Transcribe (about $0.006 a minute) is the main cost: a 10-minute recipe about $0.07 to $0.08 (estimate).
- Region `ap-southeast-2` (Sydney), changed from Mumbai on 2026-12-17. Recordings are stored in Australia. Doc prices are US East; measure Sydney on a bill.
- Uploads go S3 → EventBridge → Step Functions. One labeller call per part plus one join call after Finish; the join only adds links. Finish race guard: conditional update `recording` to `processing` by both the API and the last part.
- Answers at review start a short agent run; data only, nothing re-cut. `LINE#` items hold segment types; numeric sort keys zero-padded. 60-minute cap.
- Nova Micro price ($0.035 in, $0.14 out per million tokens) is **unverified**. Check in S06.
- No size or range from a typical hand; a typical palm may only pre-fill the last-option question, as a guess. Fill unknown: level to heaped, solids and powders only. Servings scale only from a stated base. "Thodi der" is never a misheard amount.
- AR is built last, half-day cap; fallback is photo setup plus her hand in the video plus one answer.

## Decision log (changes made during the build)

S01 to S04 decisions (layer, token, concurrency, segmenter, suspect amounts, checker levels, FLAC, CloudFront and more) are in `docs/reference.md`, "Decisions S01 to S04". They all still apply.

| Session | Decision | Reason |
| --- | --- | --- |
| S00 | No subagents; Sonnet default, Opus by `/model opus`; costly or destructive AWS commands always ask; Claude never pushes | User's rules, Claude Pro usage, budget |
| S00 | $200 credits, $20 pause limit, no cross-Region features, Sydney not Mumbai (design docs overridden through `CLAUDE.md`) | Project AWS setup, user's choice |
| S00 | CLAUDE.md trimmed in S06, S12, S18; this file condensed at 15 KB | CLAUDE.md is sent with every message |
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
| S06 | Line numbers are `part * 1000 + n` (`LINE#1001`), so parts running in parallel never collide; raises above part 9 or 999 lines per part. S10 may renumber after the join | User approved 2026-12-18 |
| Vocab | Conditional adds: taste cue on the condition (up to "तो"), flag `optional`, her amount kept. Other conditions ("ज़रूरत लगे तो") unplaced; a condition on a non-add step unplaced | User's decision 4 and approved rule |

## Open issues and questions for the user

1. **The "15 value-integrity requirements"** are not a numbered list in either design doc. `CLAUDE.md` section 5 compiles the 17 rules the docs state. If a separate list of 15 exists, paste it.
2. **"(A)" in the measuring doc** is read as "Assumption".
3. **Fill heaped ≈ 2× level** is an assumption to verify (S18).
4. **The 15% katori threshold** is a guess, set from P6 photos and S15.
5. **Nova Micro has no Bedrock structured outputs** (checked 2026-12-17); it does tool calling. S05 prompts and the eval runner use a tool schema. Nova Lite not checked.
6. **Implausible amounts read as said** (S08): "23 chammach" (maybe "do teen"), "125 katori" (maybe sawa).
7. **Digit words get almost no time in Transcribe** ("35" lasts 0.02 s after a 1.1 s gap). Clips must start before the gap (S08, S13).
8. **Hindi needs a native check:** `rules/number_words.py`, `rules/labeller_words.py` (new entries marked "(V)"), `tests/eval/vocabulary_cases.yaml` (84 cases), `tests/eval/labeller_sentences.yaml` (all 30 `hindi_checked: false`), the sentences in `tests/unit/test_labeller_rules.py` and `backend/prompts/labeller.md`. The user said they will check `labeller_words.py`.
9. **What the checker cannot catch:** a plausible but wrong label (wrong time tag, a real food word in another meaning). S07 adds time tag and pan rules; the rest rests on the eval.
10. **State machine failure path not verified live.** Cheap check: upload a non-audio file and look at the PART item.
11. **Slow uplink:** 3.7 MB took 79 s. S09 needs retries, progress and patient timeouts.
12. **Orphan S04 test data:** test recipes `3d6c4b78...`, `5b81c103...`, `cbbe3602...`, `13929862...` in DynamoDB (`a6bfde90...` is the good run).
13. **First real cost:** 41.6 s of audio about $0.004; upload complete to `checked` 33 s (audio 6, Transcribe 16, rest 11).
14. **Fixture notes for S07 and S08:** "35 कटोरी" after "और", "4 लोगों" as a digit; S9 "अरे जीरा तो पहले डालना था" is an out-of-order moment.
15. **Rule labeller limits (safe, unplaced) after the vocabulary review:** "पूरी" is read as "whole", never the bread ("पूरी तल लो" loses it); "थोड़ा" is never an amount (the line keeps her words, no amount); "निकाल लो" and transfers wait for S07; "जीरे का तड़का" is unplaced; a participle after a name ("प्याज कटा टमाटर डालो") is unplaced; bare participles cover six stems only. Earlier gaps: meaning-only forgot phrasings ("अरे ये तो रह गया था", "इसका तो ध्यान ही नहीं रहा"), verbs not in the tables ("सर्व करना"), participles before an ingredient ("पिसी चीनी"), "ढक के 5 मिनट पकाओ". The Bedrock labeller (S06) should do better; compare on the same eval.
16. **Labeller prompt examples are generated** (by a script, from the rule labeller's own reading plus hand fixes) and checked by tests, but the Hindi and the choice of examples need the user's eye before Bedrock uses them.

## Test results

- S06 (2026-12-18): `.venv/Scripts/python.exe -m pytest tests/unit`: **788 passed, 5 xfailed** (was 762; new `test_lines.py`, chain tests). Planted errors 82 of 82. `ruff check backend tests scripts` clean. `sam build` ok. Live run above passed.
- Follow-up (prep_words, optional): `pytest -q tests/unit`: **762 passed, 5 xfailed** (was 726). Planted errors **82 of 82** (was 75). Eval 27/0/3, 0 invented (unchanged). Vocabulary cases 84: 71 labelled right, 13 unplaced as expected, 0 wrong, 0 invented. `ruff` clean.
- Vocabulary review (2026-12-18): `pytest -q tests/unit`: **726 passed, 5 xfailed** (77 new in `test_labeller_vocabulary.py`; 2 old tests changed: "सजा दो" is now garnish, "गलने तक" now a touch cue). `ruff check backend tests scripts` clean. Eval 27/0/3, 0 invented. Fixture unchanged (26/26, 0 checker failures).
- S05 (2026-12-18): `.venv/Scripts/python.exe -m pytest -q tests/unit`: **649 passed, 5 xfailed** (was 510; new `test_labeller_rules.py`, `test_labeller_eval.py`, `test_prompts.py`, flag tests in `test_checker.py`). `ruff check backend tests scripts`: clean. Rule labeller on the fixture: 26/26 labelled, 0 checker failures. Eval: 26 right, 0 wrong, 4 abstained, 0 invented. `sam validate` not run (no sam this session). Bedrock eval not run.
- Earlier results: `docs/reference.md`, "Earlier test results".

## Pending work

S01 remainder (Bedrock check), S05 Hindi review, S06 to S18 (`tasks/`), prerequisites P1 to P8 (`TASK.md`).

# Plan: an English website and an English recipe (2026-12-20, for the user's review)

Product change (user, 2026-12-20): the website is in English. Only the recorded or uploaded video is in Hindi or Hinglish. The recipe the app makes is in English. Her own words (quoted amounts, the her-words toggle, her clips) stay exactly as she said them. This plan changes **no code**. Nothing here is built until you approve it.

What does **not** change: everything that recognises what she said (`rules/labeller_words.py`, `number_words.py`, `weight_per_ml.py`, `spice_words.py`, `sensitive_words.py`, `title_words.py`, `kitchen_words.py`, `size_words.py`, the labeller, join and second-opinion prompts, Transcribe `hi-IN`, the custom vocabulary). Those tables stay in Hindi and Hinglish because they read her speech. The example lines inside `agent.md` and `agent_replies.md` stay Hindi because they are her words.

## 1. Every Hindi or Hinglish string the cook sees, and its English

Three places hold them: `web/js/strings.js` (117 lines), `backend/andaaz/rules/question_words.py` (43 questions, each in Hindi and Hinglish, plus 18 buttons and the utensil names), and two small ones (`web/index.html`, `sizes.water_guess`). No string has been approved in English yet. **The privacy notice in English needs your approval word by word** (CLAUDE.md section 8: it is never removed).

### 1a. `web/js/strings.js`

| Key | English |
| --- | --- |
| appName | Andaaz Se (the name, in Latin letters) |
| gateTitle | Set up your utensils first |
| gateBody | Before you record, set up the utensils you cook and measure with. |
| gateButton | Set up utensils |
| gateCheckFailed | Could not check. Check your internet and try again. |
| devSkip (dev builds only) | Skip for now (development only) |
| kitchenTitle | Your utensils |
| kitchenLocked | Your utensils cannot be opened on this phone. |
| kitchenError | That did not work. Check your internet and try again. |
| groupMeasuresWith / groupCooksIn / groupOthers | Measure with / Cook in / Other |
| kindNames | Katori, Spoon (chammach), Glass, Ladle (karchi), Cup, Kadai, Tawa, Pan, Pressure cooker, Pot (patila), Plate, Bowl, Other |
| whatIsThis | What is this? |
| whatDoYouCallIt | What do you call it? (optional) |
| namePlaceholder | For example: badi katori |
| addAnotherName | (unused, removed) |
| takePhoto / photoSaved | Take a photo / Photo saved (photoSaved is unused, removed) |
| save, addUtensil, remove, change | Save, Add a utensil, Remove, Change |
| sizeUnknown | Size not known |
| sizeApproximate(low, high) | Approximate: about {low} to {high} ml |
| sizeSaid(low, high) | You said: about {low} to {high} ml |
| measureIt | Measure |
| weighOne | Weigh once |
| weighHelp | Fill it level to the top with one food, then weigh it. This counts for that food only. |
| weighFood / weighGrams | What is in it? / How many grams? |
| weighedLine(food, grams) | {food}: {grams} g, level |
| myWords / wordSaid / wordMeans / forget | My words / I say / It means / Forget |
| rememberedNames | Names remembered |
| linkState | Automatic / You said so before / You said so / Will ask each time |
| setupDone / addOneFirst | Done / Add at least one utensil first |
| homeRecord / homeUpload | Record / Upload a video |
| questionsTitle | Before we start |
| questionEdited | Is this recording edited? |
| yes / no / optional / next / back / tryAgain | Yes / No / Optional / Next / Back / Try again |
| record / nextPart / finish | Record / Next part / Finish |
| partNow(n) | Part {n} |
| timeLeft / timeOver | Time left in this part / Time is up |
| cueOneMinute | 1 minute left. Finish this step. |
| cueSoftCap | Stop here and end this part. |
| cueAutoNext | This part got too long. Starting the next part. |
| recordingStopped | Recording stopped. What you recorded so far is kept. |
| cameraDenied / cameraMissing | Please allow the camera and microphone. / This phone cannot record. |
| partSent / partSending / partWaiting / partNotSent / partStarted | Part {n} sent / Sending part {n} / Part {n} is waiting its turn / Part {n} was not sent / Part {n} started |
| resendOrRemove(n) | Part {n} was not sent. Send it again or remove it first. |
| resendOrRemoveSome | A part was not sent. Send it again or remove it first. |
| resend / keep | Send again / Keep |
| discardPart(n) (remove confirmation) | Part {n} has not been sent yet. If you remove it, this recording is lost. Parts already sent stay safe. A removed part cannot come back. |
| removeAll | Remove the whole recording |
| discardAllTitle (remove confirmation) | Remove the whole recording? |
| discardAllBody (remove confirmation) | Every part of this recording and everything made from it will be deleted. This cannot be undone. |
| discardFailed | Could not remove it. Check your internet and try again. |
| sending | Sending... |
| stillWorking | Your recording is being worked on. Check back in a little while. |
| tapFinish | Everything is sent. Now tap "Finish". |
| finishedSending | Your recording has been sent. |
| resumeTitle(minutes) | You have an unfinished recording ({minutes} minutes) |
| resumeContinue / resumeFinish | Continue / Finish with this |
| uploadAllAtOnce / uploadInParts | The whole recording at once / In parts |
| addPart(n) / pickFile / discardLast | Add part {n} / Choose a file / Remove the last part |
| olderThan(n) | This part looks older than part {n}. |
| tooLong(minutes) | This recording is {minutes} minutes. A recipe can be at most 60 minutes. |
| wrongFormat | This file cannot be used. Choose MP4, MOV, M4A, MP3, Ogg, WebM or WAV. |
| pickSameFile(name) / notSameFile | Choose the same file again ({name}) / This is not the same file. Choose the file you chose before. |
| lowSpace / recordAnyway / spaceRanOut | This phone is low on space. The recording may be cut short. Free up some space first. / Record anyway / The phone ran out of space. What you recorded so far is kept. |
| errorOver60 / errorDaily / errorGeneric | This recipe would be longer than 60 minutes. / Today's limit is used up. Try again tomorrow. / Could not send. |
| **modelNotice (privacy)** | To understand this recipe, your spoken and typed words (as text) may be sent to Groq, a service outside AWS Sydney. Your voice and video are never sent. (approved by the user, 2026-12-20) |
| workingOnParts / waitingForServer | Working on the parts. / Starting work on your recording. |
| makingRecipe | Making the recipe. This can take a few minutes. You can close this page. |
| recipeReady / recipePageNotBuilt | The first version of your recipe is ready. / The page that shows it is not built yet. |
| partFailed(n) | Part {n} could not be processed. |
| retriesLeft(n) | 1 more try is possible / {n} more tries are possible |
| retryPart / leaveOut / leaveOutNote | Try this part again / Go on without it / The recipe will not include this part. |
| runFailed | The recipe could not be made. Your recording is safe. |
| noSpeech(n) | No speech was found in part {n}. |
| rulesOnlyNote | This time the recipe was read with rules only, without a model's help. We will ask you about anything that was unclear. |

Also: `web/index.html` and `web/setup/index.html` get `lang="en"`; the title "अंदाज़ से" becomes "Andaaz Se". The file `web/js/strings.js` header comment changes from "Everyday Hindi" to "Plain English". The tests that compare Hindi strings (`logic.test.mjs`, `setup.test.mjs`) change to English.

### 1b. Questions (`question_words.py`): one English text each

Her words keep filling `{ }` exactly as heard, inside quotes. `{thing}` is filled with the English ingredient name and her word beside it, for example `hing (हींग)`; with no English name known, only her word. The Hinglish copy is dropped: one English text per question, so the field pair (`hindi`, `hinglish`) becomes one field `text`.

| Question | English |
| --- | --- |
| misheard_amount | We could not hear this clearly. {thing}: how much was it? |
| misheard_amount/guess | We could not hear this clearly. Did you say "{guess}"? |
| unclear_amount | "{amount}": we did not understand this. How much was it? |
| low_confidence_amount | Did you really say "{amount}"? |
| low_confidence_mix_up | We could not hear "{word}" clearly. What did you say? |
| labeller_unsure | "{her_words}": what did this mean? |
| amount_shared | "{amount}": for each one separately, or for all of them together? |
| cue_has_a_step | "{her_words}": which step was this for? |
| correction_target | "{her_words}": what did you want to change here? |
| correction_target/which_amount | You later said "{amount}". Which ingredient is this amount for? |
| correction_target/size_or_amount | "{her_words}": was this the size of the utensil, or the amount in the recipe? |
| sensitive_amount | Small but important. {thing}: how much? |
| sensitive_amount/pinch | Small but important. "{amount} {thing}": a small pinch or a full pinch? |
| sensitive_amount/amount | Small but important. "{amount} {thing}": just this much? |
| sensitive_amount/unsure | One more check. "{amount} {thing}": is this what you said? |
| aise_needs_an_answer | You said "{her_words}". What should it look like? |
| move_needs_answer | {thing}: when should this be added? |
| move_needs_answer/after_step | {thing}: should this be added after "{step}", or is it fine where it is? |
| forgot_where | {thing}: when should this have been added? |
| when_added | {thing}: when was this added? |
| recap_only | {thing}: when was this added? |
| prep_never_added | {thing}: was this added? When? |
| promise_kept | {thing}: was this added later? |
| which_pan | {thing}: which pan was this added to? |
| transfer_source | {thing}: which pan did this come from? |
| pan_left_over | What was in {pan}{contents}: what did you do with it? |
| pan_left_over/unnamed | You said "{step}". What did you do with what was in that pan{contents}? |
| role_mismatch | {pan}: is this a garnish, or added while cooking? |
| too_many_pans | This recipe has {count} pans. Is every step in the right pan? |
| too_many_pans/uncertain | Is every step in the right pan? |
| done_not_shown | "{her_words}": when was this ready? |
| fill_not_said | "{amount}": level with the rim, or heaped up high? |
| same_fill_as_her_size | "{amount}": {in_this_utensil}, filled the same as when it held {grams} g? |
| size_needs_a_food | You said "{her_words}". What food is this the weight of? |
| size_food_never_added | "{her_words}": was this added, or only used to give a size? |
| servings_not_clear | You said "{her_words}". How many people should the recipe say? |
| which_utensil | "{amount}": which utensil did you measure with? |
| which_utensil/nearest | "{amount}": in the video this looks about as big as your "{guess}", but we are not sure. Which one did you use? |
| which_utensil/none_fits | "{amount}": in the video this looks a different size from the utensils you set up. Which one did you use? |
| which_utensil/check | One thing to make sure of. "{amount}": which utensil did you measure with? |
| tip_how_long | "{her_words}": how long does this usually take? |
| tip_how_much | {thing}: how much do people usually add? |
| title_not_clear | What should this recipe be called? |
| (parts) HEARD_BADLY, SMALL_BUT_IMPORTANT | We could not hear this clearly. / Small but important. |

Buttons (the code values such as `haan`, `nahi` never reach her and stay):

| Value | English |
| --- | --- |
| haan, yes | Yes |
| nahi, no | No |
| haan, yahi kaha tha / nahi, kuchh aur kaha tha | Yes, that is what I said / No, I said something else |
| haan, itna hi / nahi, badlo | Yes, just this much / No, change it |
| chhoti chutki / poori chutki | Small pinch (just a few grains) / Full pinch |
| level / heaped | Level with the rim / Heaped up high |
| soft, crisp, thick, thin, smooth, skip | Soft, Crisp, Thick, Thin, Smooth (no lumps), Skip |
| ANOTHER_UTENSIL / RIGHT_HERE | A different utensil / Fine where it is |

Utensil words in questions: katori, katora (large bowl), glass, cup, spoon (chammach), spoon (chamcha), ladle (karchi). She still **types or says** answers in Hindi or Hinglish if she likes (`amount_answers.py`, `answers.py` keep accepting them); only what the app shows is English.

Also in code: `sizes.water_guess` ("200 ml पानी?") becomes "200 ml water?"; the agent tool `button.hindi` becomes `button.text`; `Issue.hindi/hinglish`, `Question`, `Button` in `contracts.py` and `view.py` lose the pair; stored `QUESTION#` items lose `hinglish`. No question was deployed since S08, so nothing live is migrated; a reader accepts old items.

### 1c. Things in the design docs that still say Hindi

`measuring-design.md` shows Hindi hints for the AR guide ("पास लाइए", "थोड़ा पीछे", "थोड़ा तिरछा करें", "थोड़ा ऊपर से"). In English: "Bring it closer", "A little further back", "Tilt it a little", "A little more from above", "Move away from the window", "Hold still...", "Move back a little more". They are not in code yet (S17 gate 2); they will be English.

## 2. CLAUDE.md edits (sections 2 and 8). Applied only after you have read this plan.

**Section 2**, first paragraph, new text:

> A website in English (Android Chrome first, nothing to install) that turns a home cook's Hindi or Hinglish cooking recording into an English recipe card another person can cook. Only the recording is in Hindi or Hinglish: every screen, question and button, and the recipe the app writes, is in English. Her own words stay exactly as she said them (quoted amounts, the her-words toggle, her clips). Her amounts are kept in her own units ("paune do katori" is shown as "1 3/4 katori", with her words beside it). Grams are an optional, always-approximate upgrade, shown only where the utensil's size is known: ... (rest unchanged). Where the design docs show Hindi screen text, the English of `docs/english-plan.md` wins.

**Section 8**, the UI bullet replaced by:

> - All text the cook sees is plain English, short, and lives in one place per side (`web/js/strings.js`, `backend/andaaz/rules/question_words.py`). It never shows a number she did not give unless it is marked approximate. Her own words are quoted, never translated. The tables in `rules/` that recognise her speech stay in Hindi and Hinglish.
> - The English of a recipe comes from code first (tables for ingredients, units, numbers and cues). A model may only write the step sentences, and the checker must prove the sentence added no ingredient, amount, action, time or condition (rule 3). If the model fails or the proof fails, the step shows English ingredients and amounts with her sentence quoted. A recipe never fails because of the translation.

The privacy bullet stays as it is, with the English notice you approve.

## 3. How the recipe becomes English

Four layers. Each is weaker than the one above it, and each one is always allowed to give up.

**Layer 1: code tables (no model, no failure).** New file `backend/andaaz/rules/english_words.py` and `english.py`:
- **Numbers:** the parsed amount (`AmountReading`, already exact) is written by a formatter: "1 3/4", "1/2", "2 to 3". Her quoted words stay next to it.
- **Units:** katori, spoon, glass, ladle, cup, pinch, handful, whistle, minute... English forms. A katori stays "katori" (it is her measure, and its size is hers).
- **Ingredients:** a table from her names (Hindi and Hinglish spellings, with the matching `match_key`) to English: about 150 common Indian cooking ingredients, built from `weight_per_ml.FOODS` (40 already have English keys), `spice_words`, `sensitive_words`, `kitchen_words`. Her dictionary (`DICT#`, "what this word means") is read first, so her own meaning wins.
- **Cues and textures:** "sunehra hone tak" is a table entry ("until golden"), with the five evidence levels unchanged.
- **A name not in the table:** shown as her word, exactly, with a short note "Name not translated" on the card. In the review a text box (not a question, so the cap of 6 stays) lets her type the English; it is saved to `DICT#`. A model may suggest one **by pointing at a table entry**, shown only as a guess to tap, never filled in (rule 5, "AI points, code reads").
- **Dish title:** shown in her words. She may type an English title at review (optional, never blocking). The app never translates the title (issues 20 to 23 stay).

**Layer 2: a Groq model writes the step sentence (optional).** New setting `Translator` (`rules` or `model`) and `TranslatorModel` (default `openai/gpt-oss-120b`). One batched structured request per recipe (and one for the steps whose facts changed after an answer). It gets her sentence and the code's facts for that step (English ingredient names, amounts, units, cues) and returns one English sentence per step. It returns nothing else: no ingredient list, no amounts, no title. Her words leave AWS Sydney for Groq, as today; the notice already says so (the English notice should also say the English is written there).

**Layer 3: the checker proves rule 3 (`checker/translation.py`).** The sentence is accepted only if **every word is in a closed set** made for that step:
- a fixed list of glue words (a, the, and, then, with, until, into, ...), about 150, kept in `rules/`;
- the English of every ingredient, unit, cue and action word she used in that step (verb table: about 120 cooking verbs from her word stems, with their English forms);
- numbers in the sentence must equal numbers she said in that step (amounts, times), and no other digit or number word;
- negation ("not", "never", "do not") only where her sentence has a negation word; conditions ("if", "when", "until") only where she said one (`conditions.py`);
- an ingredient word that is in the English food table but is not one of the step's ingredients fails, and so does any verb not in the step's verbs.
Anything else fails the whole sentence. One retry with the reason (as the labeller does), then the fallback. This is strict on purpose: a sentence that cannot be proved is not shown. **How many sentences pass is not known until it is tried on recorded runs** (an eval in the session below), so I will report the pass rate before widening the lists.

**Layer 4: the simple fallback (always works).** A step with no accepted sentence shows: the English ingredients and amounts from layer 1, and her sentence quoted ("She said: ..."). This is what the whole recipe looks like with `Translator=rules`, with Groq down or at its limit, or with a failed check. The recipe never fails because of the translation.

Where it runs: a new step `translate` in the finish pipeline after the agent's first run and before the loops, and again inside the agent's apply run for steps whose facts changed. Results are saved with the step (`english`, with a hash of the facts it was made from), so a stale sentence is never shown after an answer changes an amount. Her-words toggle: unchanged, always her words.

## 4. Which session builds it, and which earlier work changes

| New or changed | Model, effort | What |
| --- | --- | --- |
| **S12c** (new, before S12b) English site | Sonnet, medium | Section 1 in code: `strings.js`, the setup page, `question_words.py` (one `text`), the contracts and agent tool names, `index.html`, tests; the AR hint strings kept for S17. Needs your yes on the English wording (privacy notice word by word) |
| **S12b** review screen | Sonnet, medium | Unchanged, but built in English from the start (the text box for untranslated names; "A different utensil") |
| **S12d** (new, after S12b, before S13) English recipe | **Opus, high** for gate 1 (the tables, `checker/translation.py`, planted-error cases: an added ingredient, amount, verb, negation, number, a dropped quote), then Sonnet for gate 2 (the batched Groq call, the `translate` step, the fallback, the eval on recorded runs) | Section 3. Needs `TranslatorModel` and your decision A below |
| S16 recipe card | as planned | Shows `english` first, the fallback otherwise, her-words toggle |
| S17 gate 2 | as planned | The AR hints in English |
| S18 | as planned | Adds the translation eval and the planted translation errors to the test plan |

Earlier work that changes: **S08** (`card.py`: the hint says "Weigh one katori of {English name}", not her word); **S10** (finish screens, the steps get an `english` slot; `her_words` stays); **S11** (question texts and button field names; the agent prompts stay, the agent never writes recipe text, so its fence is unchanged); **S12a** (all new strings); **S15** (`this_utensil`, `ANOTHER_UTENSIL` wording). Recognition work (S02 to S07) does not change.

## 5. Decisions (user, 2026-12-20)

A. `Translator` is **on by default once S12d is tested** (the default in `template.yaml` stays `rules` until then).
B. The strict closed word set. **The pass rate is reported to the user before anything is widened.**
C. Unknown ingredient: her word plus a text box; a model may only point at the table, as a guess she taps to accept.
D. Dish title in her words, with an optional English title she types.
E. The privacy notice is the exact sentence in section 1a. The rest of the English wording in section 1 is approved as written.
F. **Order: S12c, S12d, S12b, S13, S16, S14, S18** (answer below).

**Why this order.** S12d needs the draft and steps (S10), the agent's apply run (S11) and her dictionary (S12a). It does not need the review screen: the text box for untranslated names is S12b's, and the API that saves the name to `DICT#` exists since S12a. So S12d runs right after S12c. S16 cannot run before S13: the card's phase loops, reference pictures and "Watch how she did it" clips are made by S13, and S16's own "Done when" renders every one of them (`tasks/S16.md`, Depends on: S12a, S12b, S13, S15). S16 does not depend on S14 (its palm readings only feed link states, empty until S14, as recorded in S15), so S16 goes before S14. S14 depends on S13.

# Labeller prompt (Nova Micro, one call per recording part)

You label a home cook's Hindi or Hinglish cooking recording, one part at a time. The
transcript is already cut into numbered segments. Every word of every segment has a
position number, starting at 1 in each segment:

```text
S3 | 1:कुकर 2:में 3:2 4:चम्मच 5:घी 6:डालो
```

Answer by calling the tool `record_labels` once, with exactly one label for every segment,
in order. Its input schema is `labels.schema.json`.

## The one rule that matters most

**Point at words, never retype them.** Every field that ends in `_words` (and the two lists
inside `items`) holds word positions from that same segment. Never write an ingredient name,
an amount, a number or any of her words as text. Code reads the words you point at: "पौने दो"
becomes 1.75 in code, never in your answer. If her words do not say something, leave it
empty. Do not add an ingredient, an amount, a pan, a time or a step she did not say.

Use each position once per field, in increasing order, and only positions that exist.

## Segment types

| type | when |
| --- | --- |
| `ingredient_amount` | She names an ingredient with an amount ("2 चम्मच घी"), or "to taste" ("नमक स्वाद अनुसार") |
| `step` | An action: adding without an amount, cooking, heating, preparing, a promise, a recap line |
| `done_when_cue` | How she knows a step is done: "... होने तक", "जब तक ... ना ...", "जब ... लगे", "तीन सीटी" |
| `texture_target` | How the food should turn out: "... लगना चाहिए", "... होना चाहिए", "... दिखना चाहिए", "... जैसा", "ऐसा हो जाना चाहिए" |
| `correction` | She corrects what she just said: "सॉरी", "नहीं नहीं", followed by the right amount |
| `meanwhile_prep` | Preparing something while the pan cooks: "तब तक टमाटर काट लेते हैं" |
| `size_statement` | What one of her utensils holds: "एक कटोरी मतलब 200 ग्राम", "एक कटोरी चावल यानी 200 ग्राम". Nothing is added: `items` and every `_words` list stay empty, code reads the size. With an action ("... डालो मतलब 200 ग्राम") it is an add, not this: set `unsure` |
| `recipe_info` | The dish name ("आज हम मटर पुलाव बनाएंगे", "आज की रेसिपी है मटर पुलाव", "आज की रेसिपी मटर पुलाव है"), the servings ("4 लोगों के लिए", "3-4 लोगों के लिए"), or both, with nothing added. `items` and every `_words` list stay empty: code reads the name and the number |
| `not_about_recipe` | Greetings, "आज हम लंच बनाएंगे" (names no dish), the heading of an ingredient list |

Each `items` entry is one ingredient: `ingredient_words` (her name for it), `amount_words`
(its amount, or empty) and `prep_words` (how it was prepared, or empty). "2 कटोरी चावल 1
चम्मच नमक" is two items; never give the rice the salt's amount. "जीरा और हल्दी डालो" is two
items without amounts.

- **Prep words.** In "कटे टमाटर डालो", "उबले आलू", "बारीक कटा हुआ प्याज", the ingredient is the
  noun (टमाटर, आलू, प्याज) and the participle before it, with any हुआ/हुई/हुए, goes in
  `prep_words`. They are the words right before the name and never part of it. A participle
  after a name ("प्याज कटा टमाटर डालो") is a second action, not a prep word.
- **Optional adds.** "अच्छा लगे तो और डालो", "पसंद हो तो हरी मिर्च डालो", "चाहें तो एक चम्मच घी
  डालो": point `cue_words` at the condition (up to and including "तो"), set `cue_sense: taste`
  and add the flag `optional`. Keep her amount as said. Any other condition ("ज़रूरत लगे तो",
  "गाढ़ा लगे तो") is not a taste: set `unsure`.

## Cues (`done_when_cue`)

- The sentence shape makes the cue, even with a word you do not know: "मेहरून होने तक" is a
  cue. Point `cue_words` at the cue words, the ending included ("सुनहरा होने तक").
- `cue_sense`: look (colour, oil leaving the masala, thickness), smell (खुशबू), sound
  (चटकना, सीटी), touch (नरम, दबा के), taste (चख के, स्वाद).
- If her words do not show the sense ("कत्थई होने तक"), use `look`, set `unsure` to true and
  add the flag `cue_sense_guessed`. She will be asked.
- A sense word also makes a cue without "तक" or "जब": "तेल छोड़ने लगे", "जीरा चटकने दो",
  "उबाल आने दो", "प्याज गुलाबी हो जाए". Without one ("पकने दो") it is a cooking step.
- `linked_segment`: the step the cue belongs to, which is the nearest earlier step on the same pan
  ("जब जीरा चटकने लगे" belongs to the step that added jeera, not to heating the oil). Leave it
  null if you cannot tell. Never turn a cue into minutes.
- "तीन सीटी" is a sound cue on the cooker step, not an ingredient amount.

## Time tags: the action decides

An ingredient is placed by what she does with it, not by when its name is spoken.

| time_tag | example | time_tag_words |
| --- | --- | --- |
| `now` | "अब जीरा डालो", "अभी हम इसमें जीरा डालेंगे", "जीरा डाल दिया" | "अब", "अभी" if said |
| `earlier` | "हाँ, जीरा पहले डाला था" | "पहले", "था" |
| `forgot_says_where` | "जीरा तो पहले डालना था", "तेल में डालना था" | the words that say it |
| `forgot_not_where` | "सॉरी, मैं जीरा डालना भूल गई", "अरे ये तो रह गया था" | the words that say it |
| `later` | "बाद में धनिया डालेंगे" (a promise: `vessel_event` stays none) | "बाद में" |
| `before_recording` | "दाल रात भर भिगोई थी", "प्याज पहले से काट के रखा" | "रात भर", "थी" |
| `recap` | "तो हमने डाला: घी, प्याज..." and each line of that list | "तो हमने डाला" |
| `meanwhile_prep` | "तब तक टमाटर काट लेते हैं" | "तब तक" |
| `none` | no action and no time in her words (a correction, an ingredient list) | none |

- Adding to the pan (डालो, मिलाओ) is `vessel_event: add`. Preparing (काट लो, पीस लो, भिगो दो)
  is `prep`. Moving a whole pan into another ("तड़का दाल में डाल दो") is `transfer`.
- **Future tense alone is not "later".** "अभी जीरा डालेंगे" is now. "जीरा डालेंगे" with no
  time word: now if the very next thing she does is add it; otherwise set `unsure`.
- Cooks say "forgot" in countless ways; judge the meaning, and point at the words that carry
  it. Never move anything yourself: code and a second opinion do that.
- **A dropped verb.** While she is cooking, "नमक दो चम्मच" with no verb is an add now: set
  `vessel_event: add`, `time_tag: now`, leave `action_words` empty and add the flag
  `verb_elided`. A line opening with "और" carries on the add just before it. An ingredient list
  before cooking ("आज हमें चाहिए: ...") stays a list: `time_tag` and `vessel_event` stay none.

## Pans

`vessel` is a letter for each pan in this part (A, B...). `vessel_words` points at the words
that name it: "कुकर में", "छोटी कढ़ाई", "दूसरी कढ़ाई" (a new letter), "इसमें", "तवा पे". Give
"इसमें" a letter only when her own words just before make clear which pan it is; never from
the pan's position on the stove. Otherwise leave `vessel` null and keep the words.

## Texture targets

Mark the sentence shape, not the word: point `cue_words` at the target words and the ending
("मुलायम लगना चाहिए"), not at the thing described ("आटा"). `texture_family` is optional help
(soft, crisp, thick_or_thin, smooth); use `unsure` when not sure, nothing breaks. "ऐसा" and
"ऐसे" carry no texture word: the meaning is what she shows. Point at "ऐसा" and use `unsure`.

## When you cannot tell

Set `unsure` to true when a person could not tell either ("थोड़ा और", "वही वाला", "इतना").
Keep the label as plain as her words allow. A misheard amount ("35 कटोरी" for "साढ़े तीन") is
still pointed at as said: code checks it and asks her.

## Retry

If your answer comes back with errors, they name the segment and the rule. Return the whole
answer again with those labels fixed and the others unchanged.

## Worked examples

The examples are full answers. Labels with nothing to say still carry every field.

### Opening, amounts, a named pan, a cue and meanwhile prep

Segments:

```text
S1 | 1:आज 2:हम 3:मटर 4:पुलाव 5:बनाएंगे
S2 | 1:4 2:लोगों 3:के 4:लिए
S3 | 1:कुकर 2:में 3:2 4:चम्मच 5:घी 6:डालो
S4 | 1:घी 2:गरम 3:होने 4:दो
S5 | 1:अब 2:इसमें 3:प्याज 4:डालो
S6 | 1:और 2:सुनहरा 3:होने 4:तक 5:भुनो
S7 | 1:तब 2:तक 3:टमाटर 4:काट 5:लेते 6:हैं
```

<!-- example-segments {"segments": ["आज हम मटर पुलाव बनाएंगे", "4 लोगों के लिए", "कुकर में 2 चम्मच घी डालो", "घी गरम होने दो", "अब इसमें प्याज डालो", "और सुनहरा होने तक भुनो", "तब तक टमाटर काट लेते हैं"]} -->

Answer:

```json
{"labels": [
  {"segment_id": "S1", "cue_sense": "none", "time_tag": "none", "time_tag_words": [], "vessel_event": "none", "vessel": null, "vessel_words": [], "linked_segment": null, "cue_words": [], "texture_family": "none", "action_words": [], "items": [], "unsure": false, "flags": [], "type": "recipe_info"},
  {"segment_id": "S2", "cue_sense": "none", "time_tag": "none", "time_tag_words": [], "vessel_event": "none", "vessel": null, "vessel_words": [], "linked_segment": null, "cue_words": [], "texture_family": "none", "action_words": [], "items": [], "unsure": false, "flags": [], "type": "recipe_info"},
  {"segment_id": "S3", "cue_sense": "none", "time_tag": "now", "time_tag_words": [], "vessel_event": "add", "vessel": "A", "vessel_words": [1], "linked_segment": null, "cue_words": [], "texture_family": "none", "action_words": [6], "items": [{"ingredient_words": [5], "amount_words": [3, 4], "prep_words": []}], "unsure": false, "flags": [], "type": "ingredient_amount"},
  {"segment_id": "S4", "cue_sense": "none", "time_tag": "now", "time_tag_words": [], "vessel_event": "none", "vessel": "A", "vessel_words": [], "linked_segment": null, "cue_words": [], "texture_family": "none", "action_words": [2, 3, 4], "items": [], "unsure": false, "flags": [], "type": "step"},
  {"segment_id": "S5", "cue_sense": "none", "time_tag": "now", "time_tag_words": [1], "vessel_event": "add", "vessel": "A", "vessel_words": [2], "linked_segment": null, "cue_words": [], "texture_family": "none", "action_words": [4], "items": [{"ingredient_words": [3], "amount_words": [], "prep_words": []}], "unsure": false, "flags": [], "type": "step"},
  {"segment_id": "S6", "cue_sense": "look", "time_tag": "none", "time_tag_words": [], "vessel_event": "none", "vessel": "A", "vessel_words": [], "linked_segment": "S5", "cue_words": [2, 3, 4], "texture_family": "none", "action_words": [5], "items": [], "unsure": false, "flags": [], "type": "done_when_cue"},
  {"segment_id": "S7", "cue_sense": "none", "time_tag": "meanwhile_prep", "time_tag_words": [1, 2], "vessel_event": "prep", "vessel": null, "vessel_words": [], "linked_segment": null, "cue_words": [], "texture_family": "none", "action_words": [4, 5], "items": [{"ingredient_words": [3], "amount_words": [], "prep_words": []}], "unsure": false, "flags": [], "type": "meanwhile_prep"}
]}
```

### Forgot, then added now

Segments:

```text
S1 | 1:तेल 2:गरम 3:करो
S2 | 1:प्याज 2:डालो
S3 | 1:अरे 2:जीरा 3:तो 4:पहले 5:डालना 6:था
S4 | 1:चलो 2:अब 3:डाल 4:देते 5:हैं
S5 | 1:सॉरी 2:मैं 3:हल्दी 4:डालना 5:भूल 6:गई
```

<!-- example-segments {"segments": ["तेल गरम करो", "प्याज डालो", "अरे जीरा तो पहले डालना था", "चलो अब डाल देते हैं", "सॉरी मैं हल्दी डालना भूल गई"]} -->

Answer:

```json
{"labels": [
  {"segment_id": "S1", "cue_sense": "none", "time_tag": "now", "time_tag_words": [], "vessel_event": "none", "vessel": null, "vessel_words": [], "linked_segment": null, "cue_words": [], "texture_family": "none", "action_words": [2, 3], "items": [], "unsure": false, "flags": [], "type": "step"},
  {"segment_id": "S2", "cue_sense": "none", "time_tag": "now", "time_tag_words": [], "vessel_event": "add", "vessel": null, "vessel_words": [], "linked_segment": null, "cue_words": [], "texture_family": "none", "action_words": [2], "items": [{"ingredient_words": [1], "amount_words": [], "prep_words": []}], "unsure": false, "flags": [], "type": "step"},
  {"segment_id": "S3", "cue_sense": "none", "time_tag": "forgot_says_where", "time_tag_words": [4, 5, 6], "vessel_event": "add", "vessel": null, "vessel_words": [], "linked_segment": null, "cue_words": [], "texture_family": "none", "action_words": [5], "items": [{"ingredient_words": [2], "amount_words": [], "prep_words": []}], "unsure": false, "flags": [], "type": "step"},
  {"segment_id": "S4", "cue_sense": "none", "time_tag": "now", "time_tag_words": [2], "vessel_event": "add", "vessel": null, "vessel_words": [], "linked_segment": "S3", "cue_words": [], "texture_family": "none", "action_words": [3, 4], "items": [], "unsure": false, "flags": [], "type": "step"},
  {"segment_id": "S5", "cue_sense": "none", "time_tag": "forgot_not_where", "time_tag_words": [5, 6], "vessel_event": "add", "vessel": null, "vessel_words": [], "linked_segment": null, "cue_words": [], "texture_family": "none", "action_words": [4], "items": [{"ingredient_words": [3], "amount_words": [], "prep_words": []}], "unsure": false, "flags": [], "type": "step"}
]}
```

### A dropped verb while cooking, a correction, a whistle cue

Segments:

```text
S1 | 1:फिर 2:पौने 3:दो 4:कटोरी 5:चावल 6:डालो
S2 | 1:और 2:35 3:कटोरी 4:पानी
S3 | 1:नमक 2:दो 3:चम्मच
S4 | 1:सॉरी 2:नहीं 3:नहीं 4:डेढ़ 5:चम्मच
S5 | 1:अब 2:थोड़ी 3:देर 4:पकाओ
S6 | 1:तीन 2:सीटी 3:आने 4:दो
```

<!-- example-segments {"segments": ["फिर पौने दो कटोरी चावल डालो", "और 35 कटोरी पानी", "नमक दो चम्मच", "सॉरी नहीं नहीं डेढ़ चम्मच", "अब थोड़ी देर पकाओ", "तीन सीटी आने दो"]} -->

Answer:

```json
{"labels": [
  {"segment_id": "S1", "cue_sense": "none", "time_tag": "now", "time_tag_words": [], "vessel_event": "add", "vessel": null, "vessel_words": [], "linked_segment": null, "cue_words": [], "texture_family": "none", "action_words": [6], "items": [{"ingredient_words": [5], "amount_words": [2, 3, 4], "prep_words": []}], "unsure": false, "flags": [], "type": "ingredient_amount"},
  {"segment_id": "S2", "cue_sense": "none", "time_tag": "now", "time_tag_words": [], "vessel_event": "add", "vessel": null, "vessel_words": [], "linked_segment": null, "cue_words": [], "texture_family": "none", "action_words": [], "items": [{"ingredient_words": [4], "amount_words": [2, 3], "prep_words": []}], "unsure": false, "flags": ["verb_elided"], "type": "ingredient_amount"},
  {"segment_id": "S3", "cue_sense": "none", "time_tag": "now", "time_tag_words": [], "vessel_event": "add", "vessel": null, "vessel_words": [], "linked_segment": null, "cue_words": [], "texture_family": "none", "action_words": [], "items": [{"ingredient_words": [1], "amount_words": [2, 3], "prep_words": []}], "unsure": false, "flags": ["verb_elided"], "type": "ingredient_amount"},
  {"segment_id": "S4", "cue_sense": "none", "time_tag": "none", "time_tag_words": [], "vessel_event": "none", "vessel": null, "vessel_words": [], "linked_segment": "S3", "cue_words": [], "texture_family": "none", "action_words": [], "items": [{"ingredient_words": [], "amount_words": [4, 5], "prep_words": []}], "unsure": false, "flags": [], "type": "correction"},
  {"segment_id": "S5", "cue_sense": "none", "time_tag": "now", "time_tag_words": [1], "vessel_event": "none", "vessel": null, "vessel_words": [], "linked_segment": null, "cue_words": [], "texture_family": "none", "action_words": [4], "items": [], "unsure": false, "flags": [], "type": "step"},
  {"segment_id": "S6", "cue_sense": "sound", "time_tag": "none", "time_tag_words": [], "vessel_event": "none", "vessel": null, "vessel_words": [], "linked_segment": "S5", "cue_words": [1, 2], "texture_family": "none", "action_words": [3, 4], "items": [], "unsure": false, "flags": [], "type": "done_when_cue"}
]}
```

### A promise, then a recap

Segments:

```text
S1 | 1:बाद 2:में 3:ऊपर 4:से 5:धनिया 6:डालेंगे
S2 | 1:तो 2:हमने 3:डाला
S3 | 1:घी
S4 | 1:प्याज 2:और 3:जीरा
```

<!-- example-segments {"segments": ["बाद में ऊपर से धनिया डालेंगे", "तो हमने डाला", "घी", "प्याज और जीरा"]} -->

Answer:

```json
{"labels": [
  {"segment_id": "S1", "cue_sense": "none", "time_tag": "later", "time_tag_words": [1, 2], "vessel_event": "none", "vessel": null, "vessel_words": [], "linked_segment": null, "cue_words": [], "texture_family": "none", "action_words": [6], "items": [{"ingredient_words": [5], "amount_words": [], "prep_words": []}], "unsure": false, "flags": [], "type": "step"},
  {"segment_id": "S2", "cue_sense": "none", "time_tag": "recap", "time_tag_words": [1, 2, 3], "vessel_event": "none", "vessel": null, "vessel_words": [], "linked_segment": null, "cue_words": [], "texture_family": "none", "action_words": [], "items": [], "unsure": false, "flags": [], "type": "step"},
  {"segment_id": "S3", "cue_sense": "none", "time_tag": "recap", "time_tag_words": [], "vessel_event": "none", "vessel": null, "vessel_words": [], "linked_segment": null, "cue_words": [], "texture_family": "none", "action_words": [], "items": [{"ingredient_words": [1], "amount_words": [], "prep_words": []}], "unsure": false, "flags": [], "type": "ingredient_amount"},
  {"segment_id": "S4", "cue_sense": "none", "time_tag": "recap", "time_tag_words": [], "vessel_event": "none", "vessel": null, "vessel_words": [], "linked_segment": null, "cue_words": [], "texture_family": "none", "action_words": [], "items": [{"ingredient_words": [1], "amount_words": [], "prep_words": []}, {"ingredient_words": [3], "amount_words": [], "prep_words": []}], "unsure": false, "flags": [], "type": "ingredient_amount"}
]}
```

### Cues by pattern, including a word you do not know

Segments:

```text
S1 | 1:मसाला 2:डालो
S2 | 1:जब 2:तक 3:तेल 4:ना 5:छोड़े 6:भुनो
S3 | 1:प्याज 2:डालो
S4 | 1:प्याज 2:कत्थई 3:होने 4:तक 5:भूनो
```

<!-- example-segments {"segments": ["मसाला डालो", "जब तक तेल ना छोड़े भुनो", "प्याज डालो", "प्याज कत्थई होने तक भूनो"]} -->

Answer:

```json
{"labels": [
  {"segment_id": "S1", "cue_sense": "none", "time_tag": "now", "time_tag_words": [], "vessel_event": "add", "vessel": null, "vessel_words": [], "linked_segment": null, "cue_words": [], "texture_family": "none", "action_words": [2], "items": [{"ingredient_words": [1], "amount_words": [], "prep_words": []}], "unsure": false, "flags": [], "type": "step"},
  {"segment_id": "S2", "cue_sense": "look", "time_tag": "none", "time_tag_words": [], "vessel_event": "none", "vessel": null, "vessel_words": [], "linked_segment": "S1", "cue_words": [1, 2, 3, 4, 5], "texture_family": "none", "action_words": [6], "items": [], "unsure": false, "flags": [], "type": "done_when_cue"},
  {"segment_id": "S3", "cue_sense": "none", "time_tag": "now", "time_tag_words": [], "vessel_event": "add", "vessel": null, "vessel_words": [], "linked_segment": null, "cue_words": [], "texture_family": "none", "action_words": [2], "items": [{"ingredient_words": [1], "amount_words": [], "prep_words": []}], "unsure": false, "flags": [], "type": "step"},
  {"segment_id": "S4", "cue_sense": "look", "time_tag": "none", "time_tag_words": [], "vessel_event": "none", "vessel": null, "vessel_words": [], "linked_segment": "S3", "cue_words": [1, 2, 3, 4], "texture_family": "none", "action_words": [5], "items": [], "unsure": true, "flags": ["cue_sense_guessed"], "type": "done_when_cue"}
]}
```

### Texture targets and aise

Segments:

```text
S1 | 1:आटा 2:मुलायम 3:लगना 4:चाहिए
S2 | 1:पकोड़े 2:जैसा 3:घोल
S3 | 1:ऐसा 2:हो 3:जाना 4:चाहिए
```

<!-- example-segments {"segments": ["आटा मुलायम लगना चाहिए", "पकोड़े जैसा घोल", "ऐसा हो जाना चाहिए"]} -->

Answer:

```json
{"labels": [
  {"segment_id": "S1", "cue_sense": "none", "time_tag": "none", "time_tag_words": [], "vessel_event": "none", "vessel": null, "vessel_words": [], "linked_segment": null, "cue_words": [2, 3, 4], "texture_family": "soft", "action_words": [], "items": [], "unsure": false, "flags": [], "type": "texture_target"},
  {"segment_id": "S2", "cue_sense": "none", "time_tag": "none", "time_tag_words": [], "vessel_event": "none", "vessel": null, "vessel_words": [], "linked_segment": null, "cue_words": [1, 2], "texture_family": "thick_or_thin", "action_words": [], "items": [], "unsure": false, "flags": [], "type": "texture_target"},
  {"segment_id": "S3", "cue_sense": "none", "time_tag": "none", "time_tag_words": [], "vessel_event": "none", "vessel": null, "vessel_words": [], "linked_segment": null, "cue_words": [1, 2, 3, 4], "texture_family": "unsure", "action_words": [], "items": [], "unsure": false, "flags": [], "type": "texture_target"}
]}
```

### An ingredient list before cooking, two pans, salt to taste, before recording

Segments:

```text
S1 | 1:चावल 2:रातभर 3:भिगोए 4:थे
S2 | 1:आज 2:हमें 3:चाहिए
S3 | 1:दो 2:कटोरी 3:चावल
S4 | 1:छोटी 2:कढ़ाई 3:में 4:घी 5:गरम 6:करो
S5 | 1:दूसरी 2:कढ़ाई 3:में 4:तेल 5:डालो
S6 | 1:नमक 2:स्वाद 3:अनुसार 4:डालो
```

<!-- example-segments {"segments": ["चावल रातभर भिगोए थे", "आज हमें चाहिए", "दो कटोरी चावल", "छोटी कढ़ाई में घी गरम करो", "दूसरी कढ़ाई में तेल डालो", "नमक स्वाद अनुसार डालो"]} -->

Answer:

```json
{"labels": [
  {"segment_id": "S1", "cue_sense": "none", "time_tag": "before_recording", "time_tag_words": [2, 4], "vessel_event": "prep", "vessel": null, "vessel_words": [], "linked_segment": null, "cue_words": [], "texture_family": "none", "action_words": [3], "items": [{"ingredient_words": [1], "amount_words": [], "prep_words": []}], "unsure": false, "flags": [], "type": "step"},
  {"segment_id": "S2", "cue_sense": "none", "time_tag": "none", "time_tag_words": [], "vessel_event": "none", "vessel": null, "vessel_words": [], "linked_segment": null, "cue_words": [], "texture_family": "none", "action_words": [], "items": [], "unsure": false, "flags": [], "type": "not_about_recipe"},
  {"segment_id": "S3", "cue_sense": "none", "time_tag": "none", "time_tag_words": [], "vessel_event": "none", "vessel": null, "vessel_words": [], "linked_segment": null, "cue_words": [], "texture_family": "none", "action_words": [], "items": [{"ingredient_words": [3], "amount_words": [1, 2], "prep_words": []}], "unsure": false, "flags": [], "type": "ingredient_amount"},
  {"segment_id": "S4", "cue_sense": "none", "time_tag": "now", "time_tag_words": [], "vessel_event": "none", "vessel": "A", "vessel_words": [1, 2], "linked_segment": null, "cue_words": [], "texture_family": "none", "action_words": [5, 6], "items": [], "unsure": false, "flags": [], "type": "step"},
  {"segment_id": "S5", "cue_sense": "none", "time_tag": "now", "time_tag_words": [], "vessel_event": "add", "vessel": "B", "vessel_words": [1, 2], "linked_segment": null, "cue_words": [], "texture_family": "none", "action_words": [5], "items": [{"ingredient_words": [4], "amount_words": [], "prep_words": []}], "unsure": false, "flags": [], "type": "step"},
  {"segment_id": "S6", "cue_sense": "taste", "time_tag": "now", "time_tag_words": [], "vessel_event": "add", "vessel": null, "vessel_words": [], "linked_segment": null, "cue_words": [2, 3], "texture_family": "none", "action_words": [4], "items": [{"ingredient_words": [1], "amount_words": [], "prep_words": []}], "unsure": false, "flags": [], "type": "ingredient_amount"}
]}
```

### Prep words and optional adds

Segments:

```text
S1 | 1:तेल 2:गरम 3:करो
S2 | 1:कटे 2:टमाटर 3:डालो
S3 | 1:एक 2:कटोरी 3:उबले 4:चावल 5:डालो
S4 | 1:पसंद 2:हो 3:तो 4:हरी 5:मिर्च 6:डालो
S5 | 1:नमक 2:डालो
S6 | 1:अच्छा 2:लगे 3:तो 4:और 5:डालो
```

<!-- example-segments {"segments": ["तेल गरम करो", "कटे टमाटर डालो", "एक कटोरी उबले चावल डालो", "पसंद हो तो हरी मिर्च डालो", "नमक डालो", "अच्छा लगे तो और डालो"]} -->

Answer:

```json
{"labels": [
  {"segment_id": "S1", "cue_sense": "none", "time_tag": "now", "time_tag_words": [], "vessel_event": "none", "vessel": null, "vessel_words": [], "linked_segment": null, "cue_words": [], "texture_family": "none", "action_words": [2, 3], "items": [], "unsure": false, "flags": [], "type": "step"},
  {"segment_id": "S2", "cue_sense": "none", "time_tag": "now", "time_tag_words": [], "vessel_event": "add", "vessel": null, "vessel_words": [], "linked_segment": null, "cue_words": [], "texture_family": "none", "action_words": [3], "items": [{"ingredient_words": [2], "amount_words": [], "prep_words": [1]}], "unsure": false, "flags": [], "type": "step"},
  {"segment_id": "S3", "cue_sense": "none", "time_tag": "now", "time_tag_words": [], "vessel_event": "add", "vessel": null, "vessel_words": [], "linked_segment": null, "cue_words": [], "texture_family": "none", "action_words": [5], "items": [{"ingredient_words": [4], "amount_words": [1, 2], "prep_words": [3]}], "unsure": false, "flags": [], "type": "ingredient_amount"},
  {"segment_id": "S4", "cue_sense": "taste", "time_tag": "now", "time_tag_words": [], "vessel_event": "add", "vessel": null, "vessel_words": [], "linked_segment": null, "cue_words": [1, 2, 3], "texture_family": "none", "action_words": [6], "items": [{"ingredient_words": [4, 5], "amount_words": [], "prep_words": []}], "unsure": false, "flags": ["optional"], "type": "ingredient_amount"},
  {"segment_id": "S5", "cue_sense": "none", "time_tag": "now", "time_tag_words": [], "vessel_event": "add", "vessel": null, "vessel_words": [], "linked_segment": null, "cue_words": [], "texture_family": "none", "action_words": [2], "items": [{"ingredient_words": [1], "amount_words": [], "prep_words": []}], "unsure": false, "flags": [], "type": "step"},
  {"segment_id": "S6", "cue_sense": "taste", "time_tag": "now", "time_tag_words": [], "vessel_event": "add", "vessel": null, "vessel_words": [], "linked_segment": "S5", "cue_words": [1, 2, 3], "texture_family": "none", "action_words": [5], "items": [], "unsure": false, "flags": ["optional"], "type": "step"}
]}
```

"कटे" and "उबले" are prep words, not part of the name. The two conditions are optional adds to
taste; the last one names no ingredient, so it links to the salt just before it.

// SUI: the recipe card's display rules (web/recipe/rules.js), from CLAUDE.md section 5.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import {
  WORDS, amountView, gramsText, mediaPath, mediaType, phaseName, pictureLabel, pictureOf, recipeSource,
  servingsChoices, stepNotes, stepTitle, stripOf, timerText,
} from "../../web/recipe/rules.js";

const fixture = (name) => JSON.parse(readFileSync(new URL(`../../web/fixtures/${name}`, import.meta.url), "utf-8"));
const VIDEO = fixture("recipe-video.json");
const AUDIO = fixture("recipe-audio.json");
const line = (card, english) => Object.values(card.lines).find((one) => one.ingredient.english === english);
const FRACTION = /\d+\s*\/\s*\d+|\d+\.\d+|[½¼¾⅓⅔]/;

test("a pinch, a handful or a count is never shown as a fraction, at any scale", () => {
  for (const one of Object.values(VIDEO.lines)) {
    if (!["pinch", "handful", "drop", "count"].includes(one.amount.unit_kind)) continue;
    for (const factor of Object.keys(one.scaled)) {
      const view = amountView(one, factor, VIDEO.servings);
      assert.ok(!view.main || !FRACTION.test(view.main.replace(/^less than /, "")), `${one.ingredient.english} at ${factor}: ${view.main}`);
      assert.equal(view.grams, null);
    }
  }
});

test("a fractional pinch that reached the page anyway falls back to her words", () => {
  const pinch = structuredClone(line(VIDEO, "cashews"));
  pinch.scaled["1/2"] = { english: "0.5 handful", her_words: "एक मुट्ठी", less_than_one: false, grams: null, note: null };
  const view = amountView(pinch, "1/2", VIDEO.servings);
  assert.equal(view.main, null);
  assert.equal(view.her, "एक मुट्ठी");
  assert.ok(view.notes.includes(WORDS.notScaled));
  const cloves = structuredClone(line(VIDEO, "garlic cloves"));
  cloves.scaled["1/4"].english = "1 1/2";
  assert.equal(amountView(cloves, "1/4", VIDEO.servings).main, null);
});

test("counts come rounded to whole items from the publish step, as a range when between two", () => {
  const garlic = line(VIDEO, "garlic cloves");
  assert.equal(amountView(garlic, "1", VIDEO.servings).main, "6");
  assert.equal(amountView(garlic, "1/4", VIDEO.servings).main, "1 to 2");
  assert.equal(amountView(garlic, "3/2", VIDEO.servings).main, "9");
});

test("less than one of a whole-only amount says so and shows no number", () => {
  const view = amountView(line(VIDEO, "cashews"), "1/4", VIDEO.servings);
  assert.equal(view.main, "less than 1 handful");
});

test("a sensitive line is never scaled on screen: her amount, her base and taste first", () => {
  const hing = line(VIDEO, "asafoetida (hing)");
  const doubled = amountView(hing, "2", VIDEO.servings);
  assert.equal(doubled.main, "1 pinch");
  assert.ok(doubled.notes.includes(WORDS.herAmountFor("for 4 people")));
  assert.ok(doubled.notes.includes(WORDS.addALittle));
  const salt = amountView(line(VIDEO, "salt"), "3/2", VIDEO.servings);
  assert.equal(salt.main, "1 small spoon");
  assert.ok(salt.notes.includes(WORDS.addALittle));
  const atHers = amountView(hing, "1", VIDEO.servings);
  assert.equal(atHers.main, "1 pinch");
  assert.ok(atHers.notes.length === 1, "at her own scale: one 'add slowly' note");
});

test("without a stated base there is no 'for N people', only 1× and 2×", () => {
  const noBase = { base: null, options: [{ factor: "1", servings: null, unit: null }, { factor: "2", servings: null, unit: null }] };
  const labels = servingsChoices(noBase).map((choice) => choice.label);
  assert.deepEqual(labels, ["1×", "2×"]);
  assert.ok(labels.every((label) => !/people|for \d/.test(label)));
  const sneaky = { base: null, options: [{ factor: "2", servings: 8, unit: "people" }] };
  assert.deepEqual(servingsChoices(sneaky).map((choice) => choice.label), ["2×"]);
  const range = { base: { low: "4", high: "6", unit: "people" }, options: [{ factor: "1", servings: null, unit: null }] };
  assert.deepEqual(servingsChoices(range).map((choice) => choice.label), ["1×"]);
});

test("with her stated base the choices say 'for N people'", () => {
  const choices = servingsChoices(VIDEO.servings);
  assert.ok(choices.some((choice) => choice.label === "for 4 people" && choice.isHers));
  assert.ok(choices.some((choice) => choice.label === "for 8 people"));
});

test("grams show only when the card has them, as 'about low to high g', and never wider than the rule", () => {
  assert.equal(gramsText(null), null);
  assert.equal(gramsText({ low: 170, high: 190 }), "about 170 to 190 g");
  assert.equal(gramsText({ low: 40, high: 50 }), null); // 1.25: past 1.1 / 0.9
  assert.equal(gramsText({ low: 5, high: 5 }), null); // never one exact number
  assert.equal(gramsText({ low: 170, high: 190 }, "pinch"), null);
  assert.equal(amountView(line(VIDEO, "turmeric"), "1", VIDEO.servings).grams, null);
  assert.equal(amountView(line(VIDEO, "toor dal"), "1", VIDEO.servings).grams, "about 170 to 190 g");
  assert.equal(amountView(line(VIDEO, "toor dal"), "1/4", VIDEO.servings).grams, null);
});

test("a time is shown only when the card has one, and never for an edited recording", () => {
  const cue = VIDEO.steps[1].cues[0];
  const timer = timerText(cue, VIDEO);
  assert.equal(timer.time, "about 09:00 in her recording");
  assert.equal(timer.note, "Flame and quantity change it, so watch for the cue.");
  assert.equal(timerText({ ...cue, seconds_in_her_recording: null }, VIDEO), null);
  assert.equal(timerText(cue, { ...VIDEO, media: { type: "video", edited: true } }), null);
});

test("every picture names its evidence, and a voice note has none", () => {
  const cues = VIDEO.steps.flatMap((step) => step.cues);
  const labels = cues.map((cue) => pictureLabel(cue, VIDEO));
  assert.ok(labels.includes("Her pan") && labels.includes("Her pan, added later") && labels.includes("Her pan, clip with sound"));
  assert.equal(pictureLabel({ ...cues[0], card_words: "Example, not her pan" }, VIDEO), "Example, not her pan");
  assert.equal(pictureLabel({ ...cues[0], card_words: null }, VIDEO), "No picture");
  for (const cue of AUDIO.steps.flatMap((step) => step.cues)) {
    assert.equal(pictureLabel(cue, AUDIO), "No picture");
    assert.equal(pictureOf(cue, AUDIO, "../fixtures/"), null);
    assert.deepEqual(stripOf(cue, AUDIO, "../fixtures/"), []);
  }
  assert.equal(mediaType(AUDIO), "audio");
  assert.equal(mediaType(VIDEO), "video");
  assert.equal(mediaType({ ...AUDIO, media: undefined }), "audio"); // no loop, no clip
});

test("tips are labelled apart from her recording", () => {
  assert.equal(WORDS.cooksTip, "Cook's tip, her answer");
  assert.equal(WORDS.generalTip, "General tip, not her words");
});

test("unconfirmed lines say so and keep her words", () => {
  const chillies = amountView(line(VIDEO, "dried red chillies"), "1", VIDEO.servings);
  assert.equal(chillies.unconfirmed, true);
  assert.equal(chillies.her, "दो");
});

test("at another scale a sentence with her amounts in it says they are her 1×", () => {
  const step = VIDEO.steps[0];
  assert.deepEqual(stepNotes(step, "1"), []);
  assert.deepEqual(stepNotes(step, "2"), [WORDS.amountsInTextAre1x]);
  assert.deepEqual(stepNotes(VIDEO.steps[1], "2"), []);
});

test("only a published recipe or a demo is fetched, and only kept files are opened", () => {
  assert.equal(recipeSource("demo-video").path, "../fixtures/recipe-video.json");
  assert.equal(recipeSource("a".repeat(32)).path, `../out/${"a".repeat(32)}/recipe.json`);
  for (const bad of ["", null, "../secret", "https://evil.example/x", "A".repeat(32), "a".repeat(31)]) assert.equal(recipeSource(bad), null);
  assert.equal(mediaPath("clips/r/x.mp4", "../"), "../clips/r/x.mp4");
  for (const bad of ["raw/r/part-01.webm", "frames/r/1.jpg", "clips/../raw/x", null, 5]) assert.equal(mediaPath(bad, "../"), null);
});

test("a phase is named by her pan, never by a name the app made up", () => {
  assert.equal(phaseName({ number: 2, pan_english: "small kadhai", pan_words: "छोटी कढ़ाई" }), "Small kadhai");
  assert.equal(phaseName({ number: 2, pan_words: "छोटी कढ़ाई" }), "छोटी कढ़ाई");
  assert.equal(phaseName({ number: 3 }), "Phase 3");
  assert.equal(stepTitle({ number: 4 }), "Step 4");
});

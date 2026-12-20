// What the recipe card shows, decided by plain functions (no page, no network), so node tests can
// check every rule of CLAUDE.md section 5 the card relies on. docs/design/ui-spec.md section 5.
// The browser never computes an amount or a gram value: the published card holds them, worked out at
// publish (backend/andaaz/published.py). These functions only choose and word what is there, and
// refuse what would break a rule.

export const WORDS = {
  aboutGrams: (low, high) => `about ${low} to ${high} g`,
  inHerRecording: (time) => `about ${time} in her recording`,
  watchTheCue: "Flame and quantity change it, so watch for the cue.",
  addALittle: "Add a little, taste first.",
  herAmountFor: (base) => `Her amount, for ${base}`,
  herAmountForHerRecipe: "Her amount, for her recipe as she made it",
  lessThan: (amount) => `less than ${amount}`,
  notScaled: "Her words, not scaled",
  amountsInTextAre1x: "Amounts in this sentence are for her 1×.",
  forPeople: (count, unit) => `for ${count} ${unit || "people"}`,
  times: (factor) => `${factorText(factor)}×`,
  noPicture: "No picture",
  cooksTip: "Cook's tip, her answer",
  generalTip: "General tip, not her words",
  unconfirmed: "unconfirmed",
  phase: (number) => `Phase ${number}`,
  step: (number) => `Step ${number}`,
  minutes: (count) => `${count} min`,
};

// Units that only come whole, and never carry grams (backend: servings.WHOLE_ONLY, card.NEVER_IN_GRAMS)
const WHOLE_ONLY = new Set(["pinch", "handful", "drop", "count"]);
// Kept files the learner may open (backend: checker/card.py SERVED). raw/ and frames/ are private.
const SERVED = ["clips/", "utensils/"];
const FIXTURES = { "demo-video": "recipe-video.json", "demo-audio": "recipe-audio.json" };
const RECIPE_ID = /^[0-9a-f]{32}$/;
const HAS_A_FRACTION = /\d+\s*\/\s*\d+|\d+\.\d+/;
// Rule 6: grams only when high over low is at most 1.1 / 0.9. Checked again here, never widened.
const NEAR_ITS_MIDDLE = 0.1;

export function factorText(factor) {
  const [top, bottom] = String(factor).split("/").map(Number);
  if (!bottom) return String(top);
  const whole = Math.floor(top / bottom);
  const rest = top % bottom;
  const fraction = { "1/2": "½", "1/4": "¼", "3/4": "¾", "1/3": "⅓", "2/3": "⅔" }[`${rest}/${bottom}`] ?? `${rest}/${bottom}`;
  return rest === 0 ? String(whole) : `${whole || ""}${fraction}`;
}

// ---- where the recipe comes from ----

// ?id= names a published recipe (32 hex) or one of the two demo fixtures. Nothing else is fetched.
export function recipeSource(id) {
  if (!id) return null;
  if (FIXTURES[id]) return { kind: "fixture", path: `../fixtures/${FIXTURES[id]}`, mediaBase: "../fixtures/" };
  if (RECIPE_ID.test(id)) return { kind: "published", path: `../out/${id}/recipe.json`, mediaBase: "../" };
  return null;
}

// A media key of the card, as a path the page may open: only kept, served files.
export function mediaPath(key, mediaBase) {
  if (typeof key !== "string" || key.includes("..") || !SERVED.some((prefix) => key.startsWith(prefix))) return null;
  return mediaBase + key;
}

// ---- the recipe as a whole ----

export function mediaType(card) {
  const said = card.media?.type;
  if (said === "video" || said === "audio") return said;
  const anyLoop = (card.phases ?? []).some((phase) => phase.loop);
  const anyClip = (card.steps ?? []).some((step) => step.cues.some((cue) => cue.watch_clip || cue.done_frame));
  return anyLoop || anyClip ? "video" : "audio";
}

export function recordedLength(seconds) {
  if (!Number.isFinite(seconds) || seconds <= 0) return null;
  return WORDS.minutes(Math.max(1, Math.round(seconds / 60)));
}

export function phaseName(phase) {
  if (phase.pan_english) return phase.pan_english.charAt(0).toUpperCase() + phase.pan_english.slice(1);
  if (phase.pan_words) return phase.pan_words; // her words, never a name the app made up
  return WORDS.phase(phase.number);
}

export function stepTitle(step) {
  return step.title || WORDS.step(step.number);
}

// ---- servings (rule 10) ----

// With her stated base: "for N people". Without one: only "1×" and "2×", never a number of people.
export function servingsChoices(servings) {
  const base = servings?.base;
  const stated = base && base.low === base.high && /^\d+$/.test(String(base.low));
  return (servings?.options ?? []).map((option) => ({
    factor: option.factor,
    label: stated && option.servings ? WORDS.forPeople(option.servings, option.unit ?? base.unit) : WORDS.times(option.factor),
    isHers: option.factor === "1",
  })).filter((choice) => stated || !/people/.test(choice.label));
}

export function herBase(servings) {
  const base = servings?.base;
  if (!base || base.low !== base.high) return null;
  return WORDS.forPeople(base.low, base.unit);
}

// ---- amounts and grams (rules 6, 7, 9) ----

export function gramsText(grams, unitKind = null) {
  if (!grams || WHOLE_ONLY.has(unitKind)) return null;
  const { low, high } = grams;
  if (!Number.isFinite(low) || !Number.isFinite(high) || low <= 0 || !(low < high)) return null;
  if (high * (1 - NEAR_ITS_MIDDLE) > low * (1 + NEAR_ITS_MIDDLE)) return null;
  return WORDS.aboutGrams(low, high);
}

// What one ingredient line shows at a scale. main: the amount in English, or null (her words only).
export function amountView(line, factor, servings) {
  const amount = line.amount ?? {};
  const unitKind = amount.unit_kind ?? null;
  const atHers = factor === "1";
  const view = { main: null, her: amount.her_words ?? null, grams: null, notes: [], unconfirmed: Boolean(line.unconfirmed) };
  const sensitive = Boolean(line.sensitive);

  if (atHers) {
    view.main = amount.english ?? null;
    view.grams = gramsText(amount.grams, unitKind);
    if (sensitive) view.notes.push(line.sensitive.note || WORDS.addALittle);
    return guardWhole(view, unitKind);
  }
  if (sensitive) {
    // A sensitive line is never scaled on screen: her amount, her base, and taste first
    view.main = amount.english ?? null;
    view.notes.push(herBase(servings) ? WORDS.herAmountFor(herBase(servings)) : WORDS.herAmountForHerRecipe, WORDS.addALittle);
    return guardWhole(view, unitKind);
  }
  const scaled = line.scaled?.[factor];
  if (!scaled) {
    view.main = amount.english ?? null;
    view.notes.push(WORDS.herAmountForHerRecipe);
    return guardWhole(view, unitKind);
  }
  if (scaled.less_than_one) view.main = amount.english ? WORDS.lessThan(amount.english) : null;
  else if (scaled.english) view.main = scaled.english;
  else view.notes.push(WORDS.notScaled);
  view.grams = gramsText(scaled.grams, unitKind);
  if (scaled.note) view.notes.push(scaled.note);
  return guardWhole(view, unitKind);
}

// Never "0.5 pinch" or "1 1/2 cloves": such a text falls back to her words
function guardWhole(view, unitKind) {
  if (view.main && WHOLE_ONLY.has(unitKind) && HAS_A_FRACTION.test(view.main.replace(/^less than /, ""))) {
    view.main = null;
    view.grams = null;
    view.notes.push(WORDS.notScaled);
  }
  return view;
}

export function stepNotes(step, factor) {
  return factor !== "1" && step.amounts_in_text ? [WORDS.amountsInTextAre1x] : [];
}

// ---- time (rule 11) ----

export function clock(seconds) {
  const whole = Math.max(0, Math.round(seconds));
  return `${String(Math.floor(whole / 60)).padStart(2, "0")}:${String(whole % 60).padStart(2, "0")}`;
}

// null: no time is shown (edited recordings, gaps between parts, or none measured)
export function timerText(cue, card) {
  const seconds = cue?.seconds_in_her_recording;
  if (seconds == null || !Number.isFinite(seconds) || seconds <= 0 || card?.media?.edited) return null;
  return { seconds, time: WORDS.inHerRecording(clock(seconds)), note: WORDS.watchTheCue };
}

// ---- pictures and tips (rules 15, 16) ----

export function pictureLabel(cue, card) {
  if (mediaType(card) === "audio") return WORDS.noPicture;
  return cue.card_words || WORDS.noPicture;
}

export function pictureOf(cue, card, mediaBase) {
  if (mediaType(card) === "audio") return null;
  return mediaPath(cue.done_frame, mediaBase);
}

export function stripOf(cue, card, mediaBase) {
  if (mediaType(card) === "audio") return [];
  return [cue.start_frame, ...(cue.visit_frames ?? []), cue.done_frame]
    .map((key) => mediaPath(key, mediaBase)).filter(Boolean);
}

export function tipsFor(card, stepNumber) {
  return (card.cooks_tips ?? []).filter((tip) => tip.step_number === stepNumber && tip.her_words);
}

// Lines grouped by the phase whose list shows them, in phase order, each line once
export function ingredientGroups(card) {
  const placed = new Set();
  const groups = [];
  for (const phase of card.phases ?? []) {
    const lines = (phase.line_numbers ?? []).map(String).filter((n) => card.lines?.[n] && !placed.has(n));
    lines.forEach((n) => placed.add(n));
    if (lines.length) groups.push({ phase, lines: lines.map((n) => card.lines[n]) });
  }
  const rest = Object.keys(card.lines ?? {}).filter((n) => !placed.has(n));
  if (rest.length) groups.push({ phase: null, lines: rest.map((n) => card.lines[n]) });
  return groups;
}

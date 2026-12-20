// Builds the recipe card from a published card (docs/design/ui-spec.md section 4). Used by the recipe
// page and by the home page's preview. Every decision about what to show is in rules.js.
import {
  WORDS, amountView, herBase, ingredientGroups, mediaPath, mediaType, phaseName, pictureLabel, pictureOf,
  recordedLength, servingsChoices, stepNotes, stepTitle, stripOf, timerText, tipsFor,
} from "./rules.js";

export const TEXT = {
  recordedIn: "Recorded in her kitchen",
  video: "video",
  voiceNote: "voice note",
  edited: "edited recording, so no times are shown",
  missingParts: (parts) => `Part ${parts.join(", ")} of her recording is missing, so some steps may be missing too.`,
  servings: "Servings",
  herRecipeIs: (base) => `Her recipe is ${base}.`,
  relativeOnly: "She did not say how many people it is for, so it scales only as a whole.",
  fewer: "Fewer servings",
  more: "More servings",
  beforeYouStart: "Before you start",
  ingredients: "Ingredients",
  ingredientsNote: "Her measures. Grams are approximate, and only where her utensil was measured.",
  steps: "Steps",
  stepsNoteVideo: "The loop on top follows the phase you are reading.",
  herWords: "Her words",
  herWordsHide: "Hide her words",
  herUtensil: "her",
  sensitive: "Small but important",
  meanwhile: "Meanwhile",
  meanwhileWith: (name) => `Meanwhile, while the ${name.toLowerCase()} is on`,
  doneWhen: "Done when",
  target: (target) => `(${target})`,
  timerStart: (time) => `Timer ${time}`,
  watch: "Still unsure? Watch how she did it",
  herClip: "Hear her say it",
  notUnderstood: "We didn't understand",
  notUnderstoodNote: "Her words that are not in any step. They are kept here as she said them.",
  cookMode: "Start cook mode",
  foot: "Amounts are her words. Grams are approximate ranges. Times are from her recording.",
};

// ---- small DOM helpers ----

export function h(tag, attributes = {}, ...children) {
  const element = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) {
    if (name.startsWith("on") && typeof value === "function") element.addEventListener(name.slice(2), value);
    else if (value === true) element.setAttribute(name, "");
    else if (value !== false && value != null) element.setAttribute(name, value);
  }
  element.append(...children.flat().filter((child) => child != null && child !== false));
  return element;
}

const SVG = "http://www.w3.org/2000/svg";
const ICONS = {
  loop: ["M4 12a8 8 0 0 1 13.7-5.6L20 8", "M20 4v4h-4", "M20 12a8 8 0 0 1-13.7 5.6L4 16", "M4 20v-4h4"],
  timer: ["M12 13V9", "M9 2h6", "M12 21a8 8 0 1 0 0-16 8 8 0 0 0 0 16z"],
  play: ["M7 4l13 8-13 8z"],
  sound: ["M4 9h4l5-4v14l-5-4H4z", "M16 9a4 4 0 0 1 0 6", "M18.5 6.5a8 8 0 0 1 0 11"],
  check: ["M5 12l5 5 9-10"],
  quote: ["M7 7h4v4H8v3H5v-4a3 3 0 0 1 2-3z", "M15 7h4v4h-3v3h-3v-4a3 3 0 0 1 2-3z"],
  warn: ["M12 3l10 18H2z", "M12 10v5", "M12 18v.5"],
};

export function icon(name) {
  const svg = document.createElementNS(SVG, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("class", "icon");
  svg.setAttribute("aria-hidden", "true");
  for (const d of ICONS[name]) {
    const path = document.createElementNS(SVG, "path");
    path.setAttribute("d", d);
    svg.append(path);
  }
  return svg;
}

const hindi = (text, tag = "span", extra = {}) => h(tag, { lang: "hi", class: `hi ${extra.class ?? ""}`.trim() }, text);
const quoted = (text, tag = "span") => hindi(`“${text}”`, tag);
let uniqueId = 0;

// A "Her words" button that opens exactly what she said
function herWordsToggle(sentences) {
  const id = `her-${uniqueId += 1}`;
  const panel = h("div", { class: "her-panel", id, hidden: true },
    ...sentences.filter(Boolean).map((sentence) => quoted(sentence, "p")));
  const toggle = h("button", { type: "button", class: "chip her-toggle", "aria-expanded": "false", "aria-controls": id }, icon("quote"), TEXT.herWords);
  toggle.addEventListener("click", () => {
    const open = toggle.getAttribute("aria-expanded") !== "true";
    toggle.setAttribute("aria-expanded", String(open));
    toggle.lastChild.textContent = open ? TEXT.herWordsHide : TEXT.herWords;
    panel.hidden = !open;
  });
  return { toggle, panel };
}

// ---- the card ----

// options: { mediaBase, factor, onFactor(factor), timers, onWatch(cue), onCookMode(), preview }
export function renderCard(card, options) {
  const video = mediaType(card) === "video";
  const parts = [header(card, video), servingsControl(card, options)];
  if (card.before_you_start?.length && !options.preview) parts.push(beforeYouStart(card));
  // The home page's preview: the first phase's list and the first step with her picture
  const shown = options.preview ? previewOf(card) : card;
  parts.push(ingredients(shown, options, video), steps(shown, options, video));
  const lost = [...(card.not_understood ?? []), ...(card.waiting ?? [])].filter((one) => one.her_words);
  if (lost.length && !options.preview) parts.push(notUnderstood(lost));
  if (!options.preview) {
    parts.push(h("button", { type: "button", class: "btn wide cook-start", onclick: () => options.onCookMode?.() }, TEXT.cookMode));
    parts.push(h("p", { class: "foot" }, TEXT.foot));
  }
  return h("article", { class: `recipe ${video ? "is-video" : "is-audio"}` }, ...parts);
}

function previewOf(card) {
  const first = card.phases?.[0];
  const step = card.steps?.find((one) => one.cues.some((cue) => cue.done_frame)) ?? card.steps?.[0];
  const lines = Object.fromEntries((first?.line_numbers ?? []).map(String).filter((n) => card.lines[n]).slice(0, 3)
    .map((n) => [n, card.lines[n]]));
  return { ...card, phases: first ? [first, ...card.phases.filter((p) => p.number === step?.phase && p !== first)] : [],
    lines, steps: step ? [step] : [] };
}

function header(card, video) {
  const facts = [TEXT.recordedIn, recordedLength(card.recorded_seconds), video ? TEXT.video : TEXT.voiceNote,
    card.media?.edited ? TEXT.edited : null].filter(Boolean).join(" · ");
  const english = card.title?.english || card.title?.her_words || "";
  return h("header", { class: "rc-head" },
    h("h1", { class: "display" }, english),
    card.title?.her_words && card.title.her_words !== english ? hindi(card.title.her_words, "p", { class: "rc-her-title" }) : null,
    h("p", { class: "muted small" }, facts),
    card.missing_parts?.length ? h("p", { class: "warn small" }, icon("warn"), " ", TEXT.missingParts(card.missing_parts)) : null);
}

function servingsControl(card, options) {
  const choices = servingsChoices(card.servings);
  const base = herBase(card.servings);
  const box = h("div", { class: "serv" });
  if (!choices.length) return box;
  const index = Math.max(0, choices.findIndex((choice) => choice.factor === options.factor));
  if (base) {
    const set = (next) => options.onFactor?.(choices[next].factor);
    const value = h("output", { class: "serv-value", "aria-live": "polite" }, choices[index].label);
    box.append(
      h("span", { class: "serv-label" }, TEXT.servings),
      h("div", { class: "stepper" },
        h("button", { type: "button", class: "round", "aria-label": TEXT.fewer, disabled: index === 0 || options.preview, onclick: () => set(index - 1) }, "−"),
        value,
        h("button", { type: "button", class: "round", "aria-label": TEXT.more, disabled: index === choices.length - 1 || options.preview, onclick: () => set(index + 1) }, "+")),
      h("p", { class: "serv-note muted xsmall" }, TEXT.herRecipeIs(base)));
  } else {
    box.append(
      h("span", { class: "serv-label" }, TEXT.servings),
      h("div", { class: "segmented", role: "group", "aria-label": TEXT.servings },
        ...choices.map((choice) => h("button", {
          type: "button", class: "chip", "aria-pressed": String(choice.factor === options.factor),
          disabled: options.preview, onclick: () => options.onFactor?.(choice.factor),
        }, choice.label))),
      h("p", { class: "serv-note muted xsmall" }, TEXT.relativeOnly));
  }
  return box;
}

function beforeYouStart(card) {
  return h("section", { class: "before", "aria-labelledby": "before-title" },
    h("h2", { class: "section-label", id: "before-title" }, TEXT.beforeYouStart),
    h("ul", { class: "before-list" }, ...card.before_you_start.map((one) => h("li", {}, quoted(one.her_words)))));
}

function ingredients(card, options, video) {
  const firstPhase = card.phases?.[0]?.number ?? 1;
  const section = h("section", { class: "ings", "data-phase": String(firstPhase), "aria-labelledby": "ing-title" },
    h("h2", { class: "section-label", id: "ing-title" }, TEXT.ingredients),
    h("p", { class: "muted xsmall ing-note" }, TEXT.ingredientsNote));
  for (const group of ingredientGroups(card)) {
    if (group.phase) section.append(h("h3", { class: "ing-phase" }, `${group.phase.number}. ${phaseName(group.phase)}`));
    const list = h("ul", { class: "ing-list" });
    for (const line of group.lines) list.append(ingredientRow(line, card, options, video));
    section.append(list);
  }
  return section;
}

function ingredientRow(line, card, options, video) {
  const view = amountView(line, options.factor, card.servings);
  const name = line.ingredient?.translated ? line.ingredient.english : line.ingredient?.her_words;
  const prep = (line.prep?.english ?? []).join(", ");
  const utensil = line.utensil;
  const photo = video && utensil ? mediaPath(utensil.photo, options.mediaBase) : null;
  const clip = video ? mediaPath(line.her_clip, options.mediaBase) : null;
  const her = herWordsToggle([line.her_words]);
  const nameBlock = h("div", { class: "ing-name" },
    h("span", { class: "ing-english" }, capitalise(name ?? "")),
    prep ? h("span", { class: "muted small" }, ` ${prep}`) : null,
    view.unconfirmed ? h("span", { class: "tag tag-unconfirmed" }, WORDS.unconfirmed) : null,
    line.sensitive ? h("span", { class: "tag tag-sensitive" }, TEXT.sensitive) : null);
  const amountBlock = h("div", { class: "ing-amount" },
    view.main ? h("b", {}, view.main) : quoted(view.her ?? ""),
    view.grams ? h("span", { class: "approx small" }, view.grams) : null,
    utensil ? h("span", { class: "ing-utensil muted xsmall" },
      photo ? h("img", { src: photo, alt: "", width: "28", height: "20", loading: "lazy" }) : null,
      `${TEXT.herUtensil} `, hindi(utensil.her_name)) : null);
  const notes = view.notes.map((note) => h("p", { class: `ing-note-line xsmall ${line.sensitive ? "warn" : "muted"}` }, note));
  if (view.her) her.panel.append(h("p", { class: "muted xsmall" }, "Her amount: ", quoted(view.her)));
  if (clip) her.panel.append(h("audio", { controls: true, preload: "none", src: clip, "aria-label": TEXT.herClip }));
  return h("li", { class: "ing" },
    h("div", { class: "ing-row" }, nameBlock, amountBlock),
    ...notes,
    h("div", { class: "ing-her" }, her.toggle, her.panel));
}

function steps(card, options, video) {
  const section = h("section", { class: "steps", "aria-labelledby": "steps-title" },
    h("h2", { class: "section-label", id: "steps-title" }, TEXT.steps),
    video && !options.preview ? h("p", { class: "muted xsmall" }, TEXT.stepsNoteVideo) : null);
  const phaseByNumber = new Map((card.phases ?? []).map((phase) => [phase.number, phase]));
  let lastPhase = null;
  for (const step of card.steps ?? []) {
    if (step.phase !== lastPhase) {
      lastPhase = step.phase;
      const phase = phaseByNumber.get(step.phase) ?? { number: step.phase };
      section.append(h("h3", { class: "phead", "data-phase": String(step.phase), id: `phase-${step.phase}` },
        `${WORDS.phase(step.phase)} · ${phaseName(phase)}`));
    }
    section.append(stepCard(step, card, options, video, phaseByNumber));
  }
  return section;
}

function stepCard(step, card, options, video, phaseByNumber) {
  const her = herWordsToggle([...(step.her_words ?? []), ...step.cues.map((cue) => cue.her_words)]);
  const withPhase = step.meanwhile && phaseByNumber.get(phaseByNumber.get(step.phase)?.meanwhile_with);
  const box = h("div", { class: "step", id: `step-${step.number}`, "data-step": String(step.number), "data-phase-of": String(step.phase) },
    h("h4", { class: "stitle" }, `${step.number}. ${stepTitle(step)}`),
    h("p", { class: "sdesc" }, step.text ?? ""),
    step.meanwhile ? h("span", { class: "tag" }, withPhase ? TEXT.meanwhileWith(phaseName(withPhase)) : TEXT.meanwhile) : null,
    ...stepNotes(step, options.factor).map((note) => h("p", { class: "note muted xsmall" }, note)));
  for (const cue of step.cues) box.append(cueBlock(cue, card, options, video));
  for (const tip of tipsFor(card, step.number)) {
    box.append(h("div", { class: "tip" }, h("span", { class: "tip-label" }, WORDS.cooksTip), quoted(tip.her_words, "p")));
  }
  box.append(h("div", { class: "ing-her" }, her.toggle, her.panel));
  return box;
}

export function cueBlock(cue, card, options, video, big = false) {
  const picture = pictureOf(cue, card, options.mediaBase);
  const strip = big ? [] : stripOf(cue, card, options.mediaBase).filter((one) => one !== picture);
  const label = pictureLabel(cue, card);
  const block = h("div", { class: `cue-block${big ? " big" : ""}` });
  const words = h("div", { class: "pictext" },
    h("b", { class: "evidence" }, label),
    h("p", {}, `${TEXT.doneWhen}: `, quoted(cue.her_words), cue.target ? ` ${TEXT.target(cue.target)}` : ""));
  block.append(h("div", { class: "help" },
    picture ? h("div", { class: "pic" }, h("img", { src: picture, alt: `${label}. ${TEXT.doneWhen}: ${cue.target ?? ""}`.trim(), loading: "lazy" })) : null,
    words));
  if (strip.length) {
    block.append(h("div", { class: "strip", "aria-label": "Her pan before it was done" },
      ...strip.map((src) => h("img", { src, alt: "", loading: "lazy" }))));
  }
  if (cue.glossary) block.append(h("p", { class: "glossary" }, h("span", { class: "tip-label" }, WORDS.generalTip), cue.glossary));
  const timer = timerText(cue, card);
  const watch = video && !options.preview ? mediaPath(cue.watch_clip, options.mediaBase) : null;
  if ((timer && !options.preview) || watch) {
    block.append(h("div", { class: "actions" },
      timer && !options.preview ? options.timers?.button(cue, timer, big) : null,
      watch ? h("button", { type: "button", class: "chip", onclick: () => options.onWatch?.(cue) }, icon("sound"), TEXT.watch) : null));
  }
  if (timer) block.append(h("p", { class: "note muted xsmall" }, `${capitalise(timer.time)}. ${timer.note}`));
  return block;
}

function notUnderstood(lost) {
  return h("section", { class: "lost", "aria-labelledby": "lost-title" },
    h("h2", { class: "section-label", id: "lost-title" }, TEXT.notUnderstood),
    h("p", { class: "muted xsmall" }, TEXT.notUnderstoodNote),
    h("ul", {}, ...lost.map((one) => h("li", {}, quoted(one.her_words)))));
}

export function capitalise(text) {
  return text ? text.charAt(0).toUpperCase() + text.slice(1) : text;
}

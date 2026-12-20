// The learner's recipe page: loads a published card (?id=), draws it, and runs the phase loop on top,
// the phase tabs, "Watch how she did it", the timers and cook mode. A voice-note recipe has no video
// area at all. What is shown and how it is worded is decided in rules.js.
import { TEXT, cueBlock, h, icon, renderCard } from "./card.js";
import { WORDS, clock, mediaPath, mediaType, phaseName, recipeSource, stepNotes, stepTitle, tipsFor } from "./rules.js";

const PAGE = {
  loading: "Opening the recipe...",
  noRecipe: "No recipe was named in this link.",
  examples: "Open an example:",
  exampleVideo: "Dal tadka, from a video",
  exampleAudio: "Dal tadka, from a voice note",
  notFound: "This recipe could not be opened. It may not be published yet, or the link is wrong.",
  loop: "Loop, muted",
  phaseOf: (n, total) => `Phase ${n} of ${total}`,
  noLoop: "No loop for this phase",
  playLoop: "Play the loop",
  pauseLoop: "Pause the loop",
  herClip: "Her clip, with sound",
  backToLoop: "Back to loop",
  stepOf: (n, total) => `Step ${n} of ${total}`,
  close: "Close",
  back: "Back",
  next: "Next",
  done: "Done",
  timeUp: "Time is up. Check the cue",
  paused: "paused",
  tapToStart: "Tap to start",
  cookMode: "Cook mode",
};

const root = document.getElementById("recipe");
const reducedMotion = globalThis.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;

const state = { card: null, mediaBase: "", factor: "1", phase: null, step: null, cookIndex: 0 };

// ---- timers: one per cue, shared by the card and cook mode ----

const timers = {
  running: new Map(), // cue segment id -> { left, total, handle }
  buttons: new Set(),
  label(cue, timer) {
    const one = this.running.get(cue.segment_id);
    if (!one) return `${clock(timer.seconds)}`;
    if (one.left <= 0) return PAGE.timeUp;
    return `${clock(one.left)}${one.handle ? "" : `, ${PAGE.paused}`}`;
  },
  button(cue, timer, big = false) {
    const button = h("button", { type: "button", class: big ? "ctimer" : "chip timer", "data-cue": cue.segment_id });
    const draw = () => {
      const one = this.running.get(cue.segment_id);
      button.replaceChildren(icon(one && one.left <= 0 ? "check" : "timer"), " ", this.label(cue, timer));
      button.classList.toggle("running", Boolean(one?.handle));
      button.classList.toggle("done", Boolean(one && one.left <= 0));
      button.setAttribute("aria-label", `${big ? PAGE.tapToStart : "Timer"}: ${timer.time}. ${this.label(cue, timer)}`);
    };
    button.addEventListener("click", () => this.toggle(cue, timer));
    button.redraw = draw;
    this.buttons.add(button);
    draw();
    return button;
  },
  toggle(cue, timer) {
    let one = this.running.get(cue.segment_id);
    if (!one || one.left <= 0) one = { left: timer.seconds, total: timer.seconds, handle: null };
    this.running.set(cue.segment_id, one);
    if (one.handle) { clearInterval(one.handle); one.handle = null; } else {
      one.handle = setInterval(() => {
        one.left = Math.max(0, one.left - 1);
        if (one.left === 0) { clearInterval(one.handle); one.handle = null; }
        this.redraw();
      }, 1000);
    }
    this.redraw();
  },
  redraw() {
    for (const button of [...this.buttons]) {
      if (!button.isConnected) this.buttons.delete(button);
      else button.redraw();
    }
  },
};

// ---- loading ----

async function boot() {
  const id = new URLSearchParams(globalThis.location.search).get("id");
  const source = recipeSource(id);
  if (!source) return showNoRecipe();
  root.replaceChildren(h("p", { class: "page-msg muted" }, PAGE.loading));
  try {
    const response = await fetch(source.path, { cache: source.kind === "fixture" ? "no-cache" : "default" });
    if (!response.ok) throw new Error(String(response.status));
    state.card = await response.json();
  } catch {
    root.replaceChildren(h("p", { class: "page-msg warn" }, PAGE.notFound));
    return undefined;
  }
  state.mediaBase = source.mediaBase;
  document.title = `${state.card.title?.english || "Recipe"} · Andaaz Se`;
  return draw();
}

function showNoRecipe() {
  root.replaceChildren(h("div", { class: "page-msg" },
    h("p", {}, PAGE.noRecipe), h("p", { class: "muted" }, PAGE.examples),
    h("ul", {}, h("li", {}, h("a", { href: "?id=demo-video" }, PAGE.exampleVideo)),
      h("li", {}, h("a", { href: "?id=demo-audio" }, PAGE.exampleAudio)))));
}

// ---- the page ----

function draw() {
  const card = state.card;
  const video = mediaType(card) === "video";
  const options = {
    mediaBase: state.mediaBase, factor: state.factor, timers,
    onFactor: (factor) => { state.factor = factor; redrawBody(); },
    onWatch: (cue) => watch(cue),
    onCookMode: () => openCook(),
  };
  const body = h("div", { class: "wrap" }, renderCard(card, options));
  root.replaceChildren(...(video ? [topArea(card)] : []), body);
  if (video) {
    state.phase = null;
    trackScroll();
    setPhase(card.phases?.[0]?.number ?? 1);
  }
}

function redrawBody() {
  const old = root.querySelector(".wrap");
  const options = {
    mediaBase: state.mediaBase, factor: state.factor, timers,
    onFactor: (factor) => { state.factor = factor; redrawBody(); },
    onWatch: (cue) => watch(cue),
    onCookMode: () => openCook(),
  };
  const fresh = h("div", { class: "wrap" }, renderCard(state.card, options));
  old.replaceWith(fresh);
  fresh.querySelector(".serv button:not([disabled])")?.focus({ preventScroll: true });
  onScroll();
}

// ---- the phase loop on top (video only) ----

function loopVideo(extraClass = "") {
  const element = h("video", { class: `loop ${extraClass}`.trim(), muted: true, loop: true, playsinline: true, preload: "metadata", "aria-hidden": "true" });
  element.muted = true; // the attribute alone does not mute in every browser
  return element;
}

function topArea(card) {
  const total = card.phases?.length ?? 0;
  const loop = loopVideo();
  const bar = h("div", { class: "lfill" });
  loop.addEventListener("timeupdate", () => {
    if (loop.duration) bar.style.width = `${(loop.currentTime / loop.duration) * 100}%`;
  });
  // A loop that never ends needs a way to stop it. With reduced motion it waits for this button.
  const playButton = h("button", { type: "button", class: "loop-play" }, h("span", {}, PAGE.playLoop));
  const label = () => { playButton.firstChild.textContent = loop.paused ? PAGE.playLoop : PAGE.pauseLoop; };
  loop.addEventListener("play", label);
  loop.addEventListener("pause", label);
  playButton.addEventListener("click", () => {
    loop.userPaused = !loop.paused;
    if (loop.paused) loop.play().catch(() => {}); else loop.pause();
  });
  const original = h("div", { class: "orig", hidden: true, role: "region", "aria-label": PAGE.herClip },
    h("div", { class: "otop" }, h("span", {}, icon("sound"), " ", PAGE.herClip),
      h("button", { type: "button", class: "obtn", onclick: () => closeWatch() }, PAGE.backToLoop)),
    h("video", { class: "orig-video", controls: true, playsinline: true, preload: "none" }),
    h("p", { class: "otext" }));
  const tabs = h("nav", { class: "tabs", "aria-label": "Phases" },
    ...(card.phases ?? []).map((phase) => h("button", {
      type: "button", class: "tab", "data-tab": String(phase.number), "aria-current": "false",
      onclick: () => jumpToPhase(phase.number),
    }, `${phase.number}. ${phaseName(phase)}`)));
  return h("div", { class: "top", id: "top" },
    h("div", { class: "loopbox" }, loop,
      h("span", { class: "badge" }, icon("loop"), PAGE.loop),
      h("span", { class: "badge badge2", id: "phase-badge" }, total ? PAGE.phaseOf(1, total) : ""),
      h("p", { class: "noloop", hidden: true }, PAGE.noLoop),
      playButton, original),
    h("div", { class: "lbar" }, bar),
    h("p", { class: "ltext", id: "loop-text" }),
    tabs);
}

function setPhase(number) {
  if (number === state.phase) return;
  state.phase = number;
  const card = state.card;
  const phase = card.phases.find((one) => one.number === number);
  const index = card.phases.indexOf(phase);
  const top = root.querySelector(".top");
  if (!top || !phase) return;
  showLoop(top.querySelector("video.loop"), top.querySelector(".noloop"), phase);
  top.querySelector("#phase-badge").textContent = PAGE.phaseOf(index + 1, card.phases.length);
  top.querySelector("#loop-text").textContent = `${phaseName(phase)}. ${PAGE.loop}`;
  for (const tab of top.querySelectorAll(".tab")) {
    const on = tab.dataset.tab === String(number);
    tab.classList.toggle("on", on);
    tab.setAttribute("aria-current", on ? "true" : "false");
    if (on) tab.scrollIntoView({ block: "nearest", inline: "nearest" });
  }
}

function showLoop(element, noLoop, phase) {
  const path = mediaPath(phase.loop, state.mediaBase);
  noLoop.hidden = Boolean(path);
  if (!path) { element.removeAttribute("src"); element.load(); return; }
  if (element.getAttribute("src") === path) return;
  element.setAttribute("src", path);
  if (!reducedMotion && !element.userPaused) element.play().catch(() => {}); // a phone may refuse until a tap
}

function jumpToPhase(number) {
  const target = number === state.card.phases[0].number ? root.querySelector(".ings") : root.querySelector(`#phase-${number}`);
  if (!target) return;
  const topHeight = root.querySelector(".top")?.offsetHeight ?? 0;
  globalThis.scrollTo({ top: target.getBoundingClientRect().top + globalThis.scrollY - topHeight - 8, behavior: reducedMotion ? "auto" : "smooth" });
  setPhase(number);
}

let ticking = false;
function trackScroll() {
  globalThis.addEventListener("scroll", () => {
    if (ticking) return;
    ticking = true;
    requestAnimationFrame(() => { ticking = false; onScroll(); });
  }, { passive: true });
}

function onScroll() {
  const top = root.querySelector(".top");
  if (!top) return;
  const line = top.getBoundingClientRect().bottom + 40;
  let phase = state.card.phases?.[0]?.number ?? 1;
  for (const marker of root.querySelectorAll("[data-phase]")) {
    if (marker.getBoundingClientRect().top <= line) phase = Number(marker.dataset.phase);
  }
  let current = null;
  for (const step of root.querySelectorAll(".step")) if (step.getBoundingClientRect().top <= line) current = step;
  for (const step of root.querySelectorAll(".step")) step.classList.toggle("on", step === current);
  state.step = current ? Number(current.dataset.step) : null;
  setPhase(phase);
}

// ---- "Watch how she did it": her kept clip, with sound, in the top area ----

function watch(cue) {
  const step = state.card.steps.find((one) => one.cues.includes(cue));
  closeCook();
  const top = root.querySelector(".top");
  const path = mediaPath(cue.watch_clip, state.mediaBase);
  if (!top || !path) return;
  if (step) {
    setPhase(step.phase);
    const box = root.querySelector(`#step-${step.number}`);
    if (box) globalThis.scrollTo({ top: box.getBoundingClientRect().top + globalThis.scrollY - top.offsetHeight - 8, behavior: reducedMotion ? "auto" : "smooth" });
  }
  const original = top.querySelector(".orig");
  const player = original.querySelector("video");
  top.querySelector("video.loop").pause();
  original.querySelector(".otext").replaceChildren(h("span", { lang: "hi", class: "hi" }, `“${cue.her_words}”`));
  original.hidden = false;
  player.src = path;
  player.play().catch(() => {});
  player.onended = () => closeWatch();
  original.querySelector(".obtn").focus();
}

function closeWatch() {
  const top = root.querySelector(".top");
  if (!top) return;
  const original = top.querySelector(".orig");
  const player = original.querySelector("video");
  player.pause();
  player.removeAttribute("src");
  player.load();
  original.hidden = true;
  const loop = top.querySelector("video.loop");
  if (!reducedMotion && !loop.userPaused) loop.play().catch(() => {});
}

// ---- cook mode: one step at a time, large text, the loop on top ----

let cookBox = null;
let wakeLock = null;

function openCook() {
  const card = state.card;
  state.cookIndex = Math.max(0, card.steps.findIndex((step) => step.number === state.step));
  root.querySelector(".top video.loop")?.pause();
  cookBox = h("div", { class: "cook", role: "dialog", "aria-modal": "true", "aria-label": PAGE.cookMode });
  document.body.append(cookBox);
  document.body.classList.add("cooking");
  navigator.wakeLock?.request("screen").then((lock) => { wakeLock = lock; }).catch(() => {});
  drawCook();
}

function closeCook() {
  if (!cookBox) return;
  cookBox.remove();
  cookBox = null;
  document.body.classList.remove("cooking");
  wakeLock?.release().catch(() => {});
  wakeLock = null;
  if (!reducedMotion) root.querySelector(".top video.loop")?.play().catch(() => {});
  root.querySelector(".cook-start")?.focus({ preventScroll: true });
}

function drawCook() {
  const card = state.card;
  const video = mediaType(card) === "video";
  const step = card.steps[state.cookIndex];
  const phase = card.phases.find((one) => one.number === step.phase) ?? { number: step.phase };
  const options = { mediaBase: state.mediaBase, factor: state.factor, timers, onWatch: (cue) => watch(cue) };
  const parts = [];
  if (video) {
    const loop = loopVideo("cook-loop");
    const path = mediaPath(phase.loop, state.mediaBase);
    if (path) { loop.setAttribute("src", path); if (!reducedMotion) loop.play().catch(() => {}); }
    parts.push(h("div", { class: "top cook-top" }, h("div", { class: "loopbox" }, loop,
      h("span", { class: "badge" }, icon("loop"), PAGE.loop),
      h("span", { class: "badge badge2" }, `${WORDS.phase(phase.number)} · ${phaseName(phase)}`))));
  }
  const cues = step.cues.map((cue) => cueBlock(cue, card, options, video, true)); // each with its big timer
  parts.push(h("div", { class: "cbody" },
    h("div", { class: "ctop" }, h("span", {}, PAGE.stepOf(state.cookIndex + 1, card.steps.length)),
      h("button", { type: "button", class: "chip", onclick: closeCook }, PAGE.close)),
    h("p", { class: "cnum" }, `${phaseName(phase)}${step.meanwhile ? `, ${TEXT.meanwhile.toLowerCase()}` : ""}`),
    h("h2", { class: "ctitle", id: "cook-title" }, stepTitle(step)),
    h("p", { class: "cdesc" }, step.text ?? ""),
    ...stepNotes(step, state.factor).map((note) => h("p", { class: "muted small" }, note)),
    ...cues,
    ...tipsFor(card, step.number).map((tip) => h("div", { class: "tip" }, h("span", { class: "tip-label" }, WORDS.cooksTip),
      h("p", { lang: "hi", class: "hi" }, `“${tip.her_words}”`)))));
  const last = state.cookIndex === card.steps.length - 1;
  parts.push(h("div", { class: "cnav" },
    h("button", { type: "button", class: "btn quiet", disabled: state.cookIndex === 0, onclick: () => moveCook(-1) }, PAGE.back),
    h("button", { type: "button", class: "btn", onclick: () => (last ? closeCook() : moveCook(1)) }, last ? PAGE.done : PAGE.next)));
  cookBox.replaceChildren(...parts);
  cookBox.setAttribute("aria-labelledby", "cook-title");
  cookBox.querySelector(".cnav .btn:not([disabled])")?.focus({ preventScroll: true });
}

function moveCook(by) {
  state.cookIndex = Math.min(state.card.steps.length - 1, Math.max(0, state.cookIndex + by));
  drawCook();
}

document.addEventListener("keydown", (event) => {
  if (!cookBox) return;
  if (event.key === "Escape") closeCook();
  if (event.key === "ArrowRight") moveCook(1);
  if (event.key === "ArrowLeft") moveCook(-1);
});

boot();

// The screens and the flow between them: gate, questions, record, upload, resume.
import { API_URL, DEV_SKIP_KITCHEN } from "../config.js";
import { Api, putChunk, whenVisible } from "./api.js";
import { PartRecorder } from "./recorder.js";
import { extensionOf, lengthProblem, minutesToClaim, timerView } from "./recorder-logic.js";
import { UploadQueue, chunkPlan } from "./queue.js";
import { Session, shouldFinishNow } from "./session.js";
import { failureNotice } from "./watch.js";
import { modelNoticeFor } from "./notice.js";
import { canLeaveOut, progressKey, screenFor } from "./progress.js";
import { startReview } from "./review.js";
import { ERROR_TEXT, S, errorText } from "./strings.js";
import { IndexedDbStorage, spaceIsLow } from "./storage.js";

const root = document.getElementById("app");
const session = new Session();
const storage = new IndexedDbStorage();
const api = new Api({ token: () => session.recipe()?.token ?? null });
const queue = new UploadQueue({
  storage, api, put: putChunk, whenActive: whenVisible, onChange: (progress) => refreshOnChange(progress),
});

// ---- small helpers ----

function h(tag, attributes = {}, ...children) {
  const element = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) {
    if (name.startsWith("on")) element.addEventListener(name.slice(2), value);
    else if (value === true) element.setAttribute(name, "");
    else if (value !== false && value != null) element.setAttribute(name, value);
  }
  element.append(...children.flat().filter((child) => child != null && child !== false));
  return element;
}
// The browser writes a null child as the word "null", so what is not there is left out first
const present = (nodes) => nodes.filter((node) => node != null && node !== false);
const show = (...nodes) => {
  stopPolling();
  root.replaceChildren(...present(nodes));
  startPolling(); // only a screen that is now on the page may look again
  wantsToLook = null; // a block that was built for another screen never starts
};
// Said before she records or uploads, whenever a model is on. Every way in uses this one card.
let modelSetting = null; // what the API said at the gate. Until it says "off", the notice is shown
const modelCard = () => {
  const text = modelNoticeFor(modelSetting);
  return text ? h("div", { class: "card notice" }, h("p", {}, text)) : null;
};
const button = (label, onclick, className = "", extra = {}) => h("button", { type: "button", class: className, onclick, ...extra }, label);

let currentRefresh = null; // the screen that wants to redraw when the upload engine changes
const sentInChunk = new Map(); // item id -> bytes of the chunk now going up
function refreshOnChange(progress) {
  if (progress?.item) sentInChunk.set(progress.item.id, progress.sent);
  currentRefresh?.();
}

function progressBar(item) {
  const chunkSize = item.plan?.chunkSize ?? 1;
  const done = Object.keys(item.done).length * chunkSize + (sentInChunk.get(item.id) ?? 0);
  return h("progress", { max: String(item.size || 1), value: String(Math.min(done, item.size || 1)) });
}

let sentBefore = 0; // parts on the server before this visit

function sentCount() { return sentBefore + queue.items.filter((i) => i.state === "sent").length; }
function unsentItems() { return queue.items.filter((i) => i.state !== "sent"); }

// "Part 3" for a part still on this phone: the number the server has given it, or the next free one.
function numberOf(item) {
  if (item.server) return item.server.part_number;
  const waiting = unsentItems().filter((i) => !i.server);
  return sentCount() + unsentItems().filter((i) => i.server && i !== item).length + waiting.indexOf(item) + 1;
}

// ---- boot ----

async function boot() {
  // A copy of the site built without the API address (opened locally) can send nothing: it says so,
  // and never pretends an upload worked. The unit tests run without a page and talk to a fake server.
  if (!API_URL && globalThis.location?.protocol?.startsWith("http")) return notConnected();
  try { await queue.load(); } catch { /* no IndexedDB: recording still works, but nothing survives a reload */ }
  await gate();
}

function notConnected() {
  const off = (label, className = "") => button(label, null, className, { disabled: true });
  show(h("h2", {}, S.uploadAreaTitle), h("p", { class: "warn" }, S.notConnected), h("p", { class: "note" }, S.uploadFormats),
    off(S.uploadAllAtOnce), off(S.uploadInParts, "quiet"), off(S.homeRecord, "quiet"));
}

async function gate() {
  show(h("p", {}, S.sending));
  let count;
  try {
    const info = await api.gateInfo(session.cookId());
    count = info.utensil_count;
    modelSetting = info.model_setting ?? null;
  } catch {
    show(h("h1", {}, S.appName), h("p", { class: "warn" }, S.gateCheckFailed), button(S.tryAgain, gate));
    return;
  }
  if (count > 0) return home();
  const card = [h("h1", {}, S.gateTitle), h("p", {}, S.gateBody),
    h("a", { class: "button", href: "setup/index.html" }, S.gateButton)];
  // DEV-ONLY-BEGIN
  if (DEV_SKIP_KITCHEN) {
    const { addSkipLink } = await import("../dev/skip-kitchen.js");
    const holder = h("div", { class: "row" });
    addSkipLink(holder, S, home);
    card.push(holder);
  }
  // DEV-ONLY-END
  show(...card);
}

async function home() {
  return openHome({ carryOn: true });
}

// carryOn: send a Finish she tapped on an earlier visit. Not after it has just failed, so that
// "back" always leads to the card where she can also resend or discard.
async function openHome({ carryOn }) {
  currentRefresh = null;
  const saved = session.recipe();
  if (saved) {
    let state = null;
    try {
      state = await api.state(saved.recipe_id);
    } catch (error) {
      if (error.status === 404 || error.status === 403) { session.clearRecipe(); await queue.forgetAll(); }
      else state = { parts: [], total_seconds: 0, status: "recording", offline: true };
    }
    if (carryOn && state && state.status === "recording" && shouldFinishNow(saved, state, unsentItems().length)) return finishFlow();
    if (state && (state.status !== "recording" || (state.finish_requested && !unsentItems().length))) return finishedCard(saved, state);
    if (state && (state.parts.length || unsentItems().length)) return resumeCard(saved, state);
  }
  show(...startButtons());
}

// The home page's upload area: uploading is the main way in, recording while she cooks stays beside it.
function startButtons() {
  return [h("h2", {}, S.uploadAreaTitle), h("p", { class: "note" }, S.uploadFormats),
    button(S.uploadAllAtOnce, () => questions("upload", "whole")),
    button(S.uploadInParts, () => questions("upload", "parts"), "quiet"),
    h("p", { class: "note" }, S.uploadPartsNote),
    button(S.homeRecord, () => questions("record"), "quiet")];
}

function review(saved) {
  return startReview({
    api, recipeId: saved.recipe_id, h, button, show,
    notice: modelNoticeFor(modelSetting), leave: home,
  });
}

// She tapped Finish and the server has it. While it has not started she may still go on or discard.
function finishedCard(saved, state) {
  currentRefresh = null;
  countSent(state);
  const notice = failureNotice(state);
  const message = h("p", { class: "warn" });
  const open = state.status === "recording";
  show(h("h1", {}, S.finishedSending), notice ? h("p", { class: "warn" }, notice) : progressBlock(saved, state), message,
    open && !state.whole ? modelCard() : null,
    open && !state.whole ? button(S.resumeContinue, () => goOn(saved, state, message), "quiet") : null,
    open ? button(S.removeAll, () => confirmDiscardAll(saved), "danger") : null,
    ...startButtons());
}

// ---- what is happening after Finish ----

let polling = null;
let wantsToLook = null; // set while a block is being built, started once its screen is shown
function stopPolling() { if (polling) { clearInterval(polling); polling = null; } }
function startPolling() {
  if (!wantsToLook) return;
  polling = setInterval(wantsToLook, POLL_MS);
  polling.unref?.(); // in tests only: a timer must not keep node alive
}
const POLL_MS = 5000;

// One block that says where the recipe is. It looks again every few seconds, and is redrawn only when
// something changed, so a tap is never lost to a redraw.
function progressBlock(saved, firstState) {
  const block = h("div", { class: "card" });
  let shown = null;
  const draw = (state) => {
    const view = screenFor(state);
    const key = progressKey(view);
    if (key === shown) return;
    shown = key;
    block.replaceChildren(...present(progressNodes(saved, state, view, () => look())));
    if (view.kind === "ready") stopPolling();
  };
  const look = async () => {
    try { draw(await api.state(saved.recipe_id)); } catch { /* a missed look is not an error: the next one tries again */ }
  };
  draw(firstState);
  wantsToLook = screenFor(firstState).kind === "ready" ? null : look;
  return block;
}

function progressNodes(saved, state, view, lookAgain) {
  const message = h("p", { class: "warn" });
  const nodes = [];
  if (view.kind === "ready") nodes.push(h("p", {}, S.recipeReady), button(S.reviewRecipe, () => review(saved)));
  else if (view.kind === "making") nodes.push(h("p", {}, S.makingRecipe));
  else if (view.kind === "parts_running") nodes.push(h("p", {}, S.workingOnParts));
  else if (view.kind === "waiting") nodes.push(h("p", {}, S.waitingForServer));
  else if (view.kind === "run_failed") {
    nodes.push(h("p", { class: "warn" }, S.runFailed), message,
      button(S.tryAgain, () => act(() => api.finish(saved.recipe_id), message, lookAgain)));
  }
  for (const part of view.failed) nodes.push(failedPartCard(saved, state, part, message, lookAgain));
  if (view.failed.length) nodes.push(message);
  for (const number of view.noSpeech) nodes.push(h("p", { class: "note" }, S.noSpeech(number)));
  // Not an error: with the model off or out of requests the rules alone make the recipe
  if (view.rulesOnly) nodes.push(h("p", { class: "note" }, S.rulesOnlyNote));
  return nodes;
}

function failedPartCard(saved, state, part, message, lookAgain) {
  const buttons = [];
  if (part.retries_left > 0) buttons.push(button(S.retryPart, () => act(() => api.retryPart(saved.recipe_id, part.part_number), message, lookAgain)));
  if (canLeaveOut(state, part)) buttons.push(button(S.leaveOut, () => act(() => api.leaveOutPart(saved.recipe_id, part.part_number), message, lookAgain), "quiet"));
  // No Remove here: the server cannot remove one part that has been sent and failed, and a plain
  // "Remove" next to it would delete the whole recording. That one is labelled "Remove the whole recording".
  return h("div", { class: "card" }, h("p", { class: "part-failed" }, S.partFailed(part.part_number)),
    part.retries_left > 0 ? h("p", { class: "note" }, S.retriesLeft(part.retries_left)) : null,
    canLeaveOut(state, part) ? h("p", { class: "note" }, S.leaveOutNote) : null,
    h("div", { class: "row" }, ...buttons));
}

async function act(call, message, lookAgain) {
  message.textContent = "";
  try { await call(); } catch { message.textContent = S.errorGeneric; return; }
  lookAgain();
}

function countSent(state) {
  queue.forgetSent();
  const sent = state.parts.filter((p) => p.upload_complete);
  sentBefore = state.whole ? Math.min(1, sent.length) : sent.length; // the pieces of one upload are one file
  sentMinutes = sent.reduce((t, p) => t + p.seconds / 60, 0);
}

// She is adding more, so an earlier Finish no longer counts. The server has to hear it first, or it
// could make the recipe while she is still cooking.
async function goOn(saved, state, message) {
  if (state.finish_requested || saved.finish_tapped) {
    try {
      await api.takeBackFinish(saved.recipe_id);
    } catch (error) {
      if (error.code === "recipe_not_recording") return home(); // too late: it is being made
      message.textContent = S.gateCheckFailed;
      return undefined;
    }
    session.rememberFinish(false);
  }
  return saved.mode === "upload" ? uploadScreen(state.whole ? "whole" : "parts") : startRecording();
}

// ---- the two optional questions ----

function questions(mode, uploadMode = "whole") {
  let edited = false;
  const people = h("input", { type: "number", min: "1", max: "100", inputmode: "numeric", placeholder: S.optional });
  const message = h("p", { class: "warn" });
  const go = button(S.next, async () => {
    go.disabled = true;
    const servings = people.value ? Number(people.value) : undefined;
    try {
      const made = await api.createRecipe({ cook_id: session.cookId(), edited, ...(servings && { servings_answer: servings }) });
      session.startRecipe({ recipe_id: made.recipe_id, token: made.edit_token, mode });
      queue.forgetSent(); // what the recording before it sent
      sentBefore = 0;
      sentMinutes = 0;
      mode === "record" ? startRecording() : uploadScreen(uploadMode);
    } catch {
      message.textContent = S.errorGeneric;
      go.disabled = false;
    }
  });
  const choice = (label, value) => button(label, (event) => {
    edited = value;
    event.target.parentElement.querySelectorAll("button").forEach((b) => b.classList.toggle("quiet", b !== event.target));
  }, value ? "quiet" : "");
  show(h("h1", {}, S.questionsTitle),
    h("div", { class: "card" }, h("p", {}, S.questionEdited), h("div", { class: "row" }, choice(S.no, false), choice(S.yes, true))),
    h("div", { class: "card" }, h("p", {}, S.questionPeople), people),
    modelCard(), message, go, button(S.back, home, "quiet"));
}

// ---- part list shared by recording and upload ----

function partList() {
  const rows = [];
  for (let n = 1; n <= sentBefore; n += 1) rows.push(h("p", { class: "part-sent" }, S.partSent(n)));
  for (const item of queue.items) {
    const n = numberOf(item);
    if (item.state === "sent") rows.push(h("p", { class: "part-sent" }, S.partSent(n)));
    else if (item.state === "failed") rows.push(failedCard(item, n));
    else rows.push(h("p", { class: "note" }, item.state === "uploading" ? S.partSending(n) : S.partWaiting(n)),
      item.state === "uploading" ? progressBar(item) : null,
      item.warning ? h("p", { class: "warn" }, S.olderThan(item.warning.part_number)) : null);
  }
  return h("div", { class: "card" }, ...rows);
}

function failedCard(item, n) {
  const message = h("p", { class: "warn" });
  const needsFile = queue.needsFile(item);
  const picker = h("input", { type: "file", hidden: true, accept: ".mp4,.mov,.m4a,.mp3,.ogg,.wav,.webm,video/*,audio/*" });
  picker.addEventListener("change", async () => {
    const file = picker.files[0];
    if (!file) return;
    if (!(await queue.attachFile(item.id, file))) { message.textContent = S.notSameFile; return; }
    queue.retry(item.id);
  });
  const resend = needsFile
    ? button(S.pickSameFile(item.fileMeta.name), () => picker.click())
    : button(S.resend, () => queue.retry(item.id));
  const reason = item.error && item.error !== "network" && item.error !== "interrupted" && item.error !== "file_needed"
    ? h("p", { class: "note" }, ERROR_TEXT[item.error] ?? S.errorGeneric) : null;
  return h("div", { class: "card" }, h("p", { class: "part-failed" }, S.partNotSent(n)), reason, message, picker,
    h("div", { class: "row" }, resend, button(S.remove, () => confirmDiscardPart(item, n, message), "danger")));
}

function confirmDiscardPart(item, n, message) {
  const previous = currentRefresh;
  currentRefresh = null;
  show(h("h1", {}, S.partNotSent(n)), h("p", {}, S.discardPart(n)), message,
    button(S.remove, async () => {
      try { await queue.discard(item.id); } catch { message.textContent = S.discardFailed; return; }
      currentRefresh = previous;
      previous?.();
    }, "danger"),
    button(S.keep, () => { currentRefresh = previous; previous?.(); }, "quiet"));
}

// ---- finish: waits for every part, and never spins for ever ----

let finishing = false;

async function finishFlow() {
  if (finishing) return;
  finishing = true;
  session.rememberFinish(true);
  const saved = session.recipe();
  currentRefresh = null;
  show(h("h1", {}, S.sending));
  let result;
  try {
    result = await queue.finish(saved.recipe_id);
  } catch { // the phone's own storage failed: she can still try again
    result = { ok: false, stuck: null, error: "network" };
  } finally {
    finishing = false;
  }
  if (result.ok) {
    await watchServer(saved);
    return;
  }
  // Stuck: say so, with the buttons. When she resends and it goes through, carry on to the end.
  const stuck = result.stuck;
  const body = h("div");
  const draw = () => {
    const failed = queue.failed();
    if (!failed && stuck) { finishFlow(); return; }
    body.replaceChildren(failed ? failedCard(failed, numberOf(failed)) : h("p", { class: "warn" }, errorText(result.error)));
  };
  currentRefresh = stuck ? draw : null;
  draw();
  // A part on the server with no copy here. Never for a whole upload: there the "last part" is everything.
  const serverPart = result.error === "part_not_uploaded" && !(await isWhole(saved));
  show(h("h1", {}, S.errorGeneric), body,
    stuck ? null : serverPart ? button(S.remove, () => confirmDiscardServerPart(saved), "danger") : button(S.resend, finishFlow),
    button(S.back, () => openHome({ carryOn: false }), "quiet"));
}

async function isWhole(saved) {
  try { return (await api.state(saved.recipe_id)).whole; } catch { return true; } // unsure: offer no delete
}

// After Finish the card shows where the recipe is, and the server's check of a file's real length
// (over 60 minutes) with the same words as the browser's own check.
async function watchServer(saved) {
  return openHome({ carryOn: false });
}

// A part that is on the server but has no copy on this phone: ask once, say what goes.
async function confirmDiscardServerPart(saved) {
  const message = h("p", { class: "warn" });
  let number = 0;
  try {
    const state = await api.state(saved.recipe_id);
    number = state.parts.filter((p) => !p.upload_complete).map((p) => p.part_number).pop() ?? 0;
  } catch { /* the number is only for the sentence */ }
  show(h("h1", {}, S.partNotSent(number)), h("p", {}, S.discardPart(number)), message,
    button(S.remove, async () => {
      try { await api.discardLast(saved.recipe_id); } catch { message.textContent = S.discardFailed; return; }
      home();
    }, "danger"),
    button(S.keep, home, "quiet"));
}

// ---- recording ----

async function startRecording() {
  if (await spaceIsLow(storage)) {
    show(h("p", { class: "warn" }, S.lowSpace), button(S.recordAnyway, openRecorder), button(S.back, home, "quiet"));
    return;
  }
  openRecorder();
}

async function openRecorder() {
  const saved = session.recipe();
  try { await navigator.storage?.persist?.(); } catch { /* optional */ }
  const timer = h("div", { class: "timer" }, "10:00");
  const cue = h("p", { class: "cue" });
  const notice = h("p", { class: "note" });
  const heading = h("h1", {}, S.partNow(sentCount() + unsentItems().length + 1));
  const preview = h("video", { class: "preview", muted: true, playsinline: true, autoplay: true });
  const list = h("div");
  let recorder;
  let partOpen = false;
  const redraw = () => { list.replaceChildren(partList()); heading.textContent = S.partNow(sentCount() + unsentItems().length + (partOpen ? 1 : 1)); };
  currentRefresh = redraw;

  const actions = h("div", { class: "row" });
  const draw = () => {
    actions.replaceChildren(...(partOpen
      ? [button(S.nextPart, () => nextPart()), button(S.finish, finishAll, "quiet")]
      : [button(S.record, begin)]));
  };
  async function begin() {
    try { await recorder.startPart(); } catch { cue.textContent = S.cameraMissing; return; }
    partOpen = true; draw(); redraw();
  }
  async function nextPart(automatic = false) {
    partOpen = false;
    await recorder.endPart();
    await begin();
    if (automatic === true) { // she did not tap, so tell her a new part has started
      notice.textContent = S.partStarted(sentCount() + unsentItems().length + 1);
      setTimeout(() => { notice.textContent = ""; }, 10000);
    }
  }
  async function finishAll() {
    partOpen = false;
    await recorder.endPart();
    await recorder.close();
    finishFlow();
  }
  recorder = new PartRecorder({
    storage, queue, recipeId: saved.recipe_id,
    onTick: (seconds) => {
      const view = timerView(seconds);
      timer.textContent = view.text;
      timer.classList.toggle("over", view.over);
      cue.textContent = { oneMinute: S.cueOneMinute, softCap: S.cueSoftCap, autoNext: S.cueAutoNext }[view.cue] ?? "";
    },
    onProblem: (problem) => {
      if (problem === "autoNext") nextPart(true);
      else if (problem === "space") { cue.textContent = S.spaceRanOut; finishAll(); }
      else if (problem === "stopped") { partOpen = false; recorder.endPart().then(() => { cue.textContent = S.recordingStopped; draw(); }); }
    },
  });
  show(heading, h("p", { class: "note" }, S.timeLeft), timer, cue, notice, preview, actions, list);
  try {
    preview.srcObject = await recorder.open();
  } catch (error) {
    cue.textContent = error?.name === "NotAllowedError" ? S.cameraDenied : S.cameraMissing;
    return;
  }
  draw(); redraw();
}

// ---- uploading a finished recording ----

function readDuration(file, extension) {
  return new Promise((resolve) => {
    const element = document.createElement(["m4a", "mp3", "ogg", "wav"].includes(extension) ? "audio" : "video");
    const url = URL.createObjectURL(file);
    const done = (value) => { URL.revokeObjectURL(url); resolve(value); };
    element.preload = "metadata";
    element.onloadedmetadata = () => done(element.duration);
    element.onerror = () => done(NaN);
    setTimeout(() => done(NaN), 15000);
    element.src = url;
  });
}

function minutesOnRecipe() {
  return queue.items.reduce((total, item) => total + (item.minutes || 0), 0) + sentMinutes;
}
let sentMinutes = 0;

function uploadScreen(mode) {
  const saved = session.recipe();
  const message = h("p", { class: "warn" });
  const list = h("div");
  const hint = h("p", { class: "note" });
  let finishButton = null;
  // "Part 1 sent" looks like the end, but nothing is finished until she taps Finish. The button is
  // changed in place: replacing it on every progress event could swallow her tap.
  const showWhatIsLeft = () => {
    const allSent = sentCount() > 0 && !unsentItems().length;
    const text = allSent ? S.tapFinish : "";
    if (hint.textContent !== text) hint.textContent = text;
    finishButton?.setAttribute("class", allSent ? "" : "quiet");
  };
  currentRefresh = () => { list.replaceChildren(partList()); showWhatIsLeft(); };
  currentRefresh();
  const picker = h("input", { type: "file", hidden: true, accept: ".mp4,.mov,.m4a,.mp3,.ogg,.wav,.webm,video/*,audio/*" });
  const actions = h("div", { class: "row" });

  const draw = () => {
    const next = sentCount() + unsentItems().length + 1;
    const whole = mode === "whole";
    const hasOne = sentCount() + unsentItems().length > 0;
    finishButton = hasOne ? button(S.finish, finishFlow, "quiet") : null;
    actions.replaceChildren(...present([
      hasOne && whole ? null : button(whole ? S.pickFile : S.addPart(next), () => picker.click()),
      finishButton,
      hasOne && !whole ? button(S.discardLast, discardLastSent, "quiet") : null,
    ]));
    showWhatIsLeft();
  };

  async function discardLastSent() {
    try { await api.discardLast(saved.recipe_id); sentBefore = Math.max(0, sentBefore - 1); message.textContent = ""; }
    catch { message.textContent = S.discardFailed; }
    currentRefresh(); draw();
  }

  picker.addEventListener("change", () => {
    const file = picker.files[0];
    picker.value = "";
    if (file) addFile(file);
  });
  // A file dropped on the area goes the same way as a chosen one, while a file may still be added
  const canAdd = () => mode !== "whole" || sentCount() + unsentItems().length === 0;
  const dropArea = h("div", {
    class: "drop",
    ondragover: (event) => { if (canAdd()) event.preventDefault(); },
    ondrop: (event) => {
      event.preventDefault();
      const file = event.dataTransfer?.files?.[0];
      if (file && canAdd()) addFile(file);
    },
  }, h("p", { class: "note" }, S.dropHere), h("p", { class: "note" }, S.uploadFormats), actions);

  async function addFile(file) {
    message.textContent = "";
    const extension = extensionOf(file.name);
    if (!extension) { message.textContent = S.wrongFormat; return; }
    const duration = await readDuration(file, extension);
    const problem = lengthProblem(duration, minutesOnRecipe());
    if (problem) {
      message.textContent = S.tooLong(problem.minutes);
      return; // nothing has been sent
    }
    const kind = mode === "whole" ? "whole" : "uploaded_part";
    const plan = chunkPlan(file.size);
    await queue.enqueue({
      id: queue.nextId(), recipe_id: saved.recipe_id, kind, extension, minutes: minutesToClaim(duration, minutesOnRecipe()),
      recorded_at: new Date(file.lastModified).toISOString(), size: file.size, plan, source: "file",
      fileMeta: { name: file.name, size: file.size, lastModified: file.lastModified },
    }, file);
    draw();
  }

  draw();
  show(h("h1", {}, mode === "whole" ? S.uploadAllAtOnce : S.uploadInParts), picker, hint, dropArea, message, list);
}

// ---- resume ----

function resumeCard(saved, state) {
  countSent(state);
  const minutes = Math.round(state.total_seconds / 60 + unsentItems().filter((i) => !i.server).reduce((t, i) => t + i.minutes, 0));
  const failedHere = h("div");
  const hadUnsent = unsentItems().length > 0;
  currentRefresh = () => {
    failedHere.replaceChildren(...unsentItems().length ? [partList()] : []);
    // She had tapped Finish and only this part was missing: carry on to the end
    if (hadUnsent && saved.finish_tapped && sentCount() && !unsentItems().length) finishFlow();
  };
  currentRefresh();
  const message = h("p", { class: "warn" }, failureNotice(state) ?? "");
  const finishHere = () => {
    const unsent = queue.failed();
    if (unsent) { message.textContent = S.resendOrRemove(numberOf(unsent)); return; } // she decides first
    finishFlow();
  };
  show(h("h1", {}, S.resumeTitle(minutes)), message, failedHere, modelCard(),
    button(S.resumeContinue, () => goOn(saved, state, message)),
    button(S.resumeFinish, finishHere, "quiet"),
    button(S.removeAll, () => confirmDiscardAll(saved), "danger"));
}

function confirmDiscardAll(saved) {
  const message = h("p", { class: "warn" });
  show(h("h1", {}, S.discardAllTitle), h("p", {}, S.discardAllBody), message,
    button(S.removeAll, async () => {
      try {
        await api.discardRecipe(saved.recipe_id);
      } catch (error) {
        if (error.status !== 404) { message.textContent = S.discardFailed; return; }
      }
      session.clearRecipe();
      await queue.forgetAll();
      sentBefore = 0;
      home();
    }, "danger"),
    button(S.keep, home, "quiet"));
}

boot();

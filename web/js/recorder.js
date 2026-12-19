// Recording in parts with Chrome's recorder. Every second of video is written to the phone
// (IndexedDB) while it is recorded, so a crash, a call or a locked screen loses at most a second.
import { chunkPlan } from "./queue.js";
import { AUTO_NEXT_SECONDS } from "./recorder-logic.js";

const SLICE_MS = 1000;

function pickMimeType() {
  for (const type of ["video/webm;codecs=vp8,opus", "video/webm;codecs=vp9,opus", "video/webm"]) {
    if (MediaRecorder.isTypeSupported(type)) return type;
  }
  return "";
}

export class PartRecorder {
  constructor({ storage, queue, recipeId, onTick, onProblem }) {
    Object.assign(this, { storage, queue, recipeId, onTick, onProblem });
    this.stream = null;
    this.recorder = null;
    this.item = null;
    this.timer = null;
    this.wakeLock = null;
    this.stopping = false;
  }

  async open() {
    this.stream = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: "environment", width: { ideal: 1280 }, height: { ideal: 720 } }, audio: true,
    });
    await this._keepScreenOn();
    document.addEventListener("visibilitychange", this._reacquire);
    return this.stream;
  }

  _reacquire = () => { if (document.visibilityState === "visible" && this.stream) this._keepScreenOn(); };

  async _keepScreenOn() {
    try { this.wakeLock = await navigator.wakeLock?.request("screen"); } catch { /* the phone may refuse */ }
  }

  async startPart() {
    const id = this.queue.nextId();
    this.item = {
      id, recipe_id: this.recipeId, kind: "recorded", extension: "webm", source: "slices", state: "recording",
      minutes: 0, size: 0, plan: null, recorded_at: new Date().toISOString(), fileMeta: null, done: {}, server: null,
    };
    await this.storage.putItem(this.item);
    let index = 0;
    let size = 0;
    let writing = Promise.resolve();
    const mimeType = pickMimeType();
    this.recorder = new MediaRecorder(this.stream, { videoBitsPerSecond: 1_500_000, ...(mimeType && { mimeType }) });
    this.recorder.ondataavailable = (event) => {
      if (!event.data.size) return;
      const slice = index++;
      size += event.data.size;
      writing = writing.then(() => this.storage.putSlice(id, slice, event.data)).catch((error) => {
        if (error?.name === "QuotaExceededError") this.onProblem?.("space");
      });
    };
    this.finished = new Promise((resolve) => {
      this.recorder.onstop = async () => { await writing; resolve({ size }); };
    });
    this.startedAt = Date.now();
    this.recorder.start(SLICE_MS);
    this.timer = setInterval(() => {
      const seconds = (Date.now() - this.startedAt) / 1000;
      this.onTick?.(seconds);
      if (seconds >= AUTO_NEXT_SECONDS) this.onProblem?.("autoNext");
    }, 500);
    this.recorder.onerror = () => this.onProblem?.("stopped");
  }

  // Ends this part and hands it to the upload engine. The copy on the phone stays until the server confirms it.
  async endPart() {
    if (!this.recorder || this.stopping) return null;
    this.stopping = true;
    clearInterval(this.timer);
    if (this.recorder.state !== "inactive") this.recorder.stop();
    const { size } = await this.finished;
    const seconds = Math.max(1, (Date.now() - this.startedAt) / 1000);
    const item = { ...this.item, size, minutes: seconds / 60, plan: chunkPlan(size) };
    this.recorder = null;
    this.stopping = false;
    if (size === 0) {
      await this.storage.deleteItem(item.id);
      return null;
    }
    this.queue.items = this.queue.items.filter((i) => i.id !== item.id);
    await this.queue.enqueue(item);
    return item;
  }

  async close() {
    clearInterval(this.timer);
    document.removeEventListener("visibilitychange", this._reacquire);
    this.stream?.getTracks().forEach((track) => track.stop());
    try { await this.wakeLock?.release(); } catch { /* already released */ }
    this.stream = null;
  }
}

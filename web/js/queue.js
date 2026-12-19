// The upload engine. Parts are sent strictly one after another, in the order they were made.
//
// Rules this file keeps (user, 2026-12-19):
//  - The original stays until the server confirms it with /complete. Only then is the local copy deleted.
//  - A retry continues an unfinished upload from what S3 already holds. It never restarts from zero
//    and never asks her to record again.
//  - After 3 automatic retries with waiting in between, it stops and says so. No endless spinner.
//  - A part that fails never deletes, changes or blocks a part that was already sent.
//  - Discarding a part that failed deletes only that part: on the server only if it is there.

export const MAX_RETRIES = 3;
export const BACKOFF_MS = [1000, 3000, 8000];
export const MIN_CHUNK_BYTES = 8 * 1024 * 1024; // S3 wants at least 5 MiB per chunk except the last
export const MAX_CHUNKS = 190; // the server allows 200
const LINK_LIFETIME_MS = 10 * 60 * 1000; // links last 15 minutes

export class ApiError extends Error {
  constructor(status, code) {
    super(code);
    this.status = status;
    this.code = code;
  }
}

export function chunkPlan(size) {
  const chunkSize = Math.max(MIN_CHUNK_BYTES, Math.ceil(size / MAX_CHUNKS));
  return { chunkSize, chunks: Math.max(1, Math.ceil(size / chunkSize)) };
}

// Only trouble that may go away by itself is tried again. A 4xx answer is a real answer.
export function isRetryable(error) {
  if (error instanceof ApiError) return error.status >= 500;
  return true; // the network, or a PUT that died
}

export function sameFile(meta, file) {
  return meta.name === file.name && meta.size === file.size && meta.lastModified === file.lastModified;
}

export class UploadQueue {
  constructor({ storage, api, put, sleep, whenActive, onChange, now }) {
    this.storage = storage;
    this.api = api;
    this.put = put; // (url, blob, onProgress) => etag
    this.sleep = sleep ?? ((ms) => new Promise((r) => setTimeout(r, ms)));
    this.whenActive = whenActive ?? (async () => {});
    this.onChange = onChange ?? (() => {});
    this.now = now ?? (() => Date.now());
    this.items = [];
    this.files = new Map(); // item id -> File, never saved: she picks it again after a reload
    this.links = new Map(); // item id -> { urls, at }
    this.blobs = new Map(); // item id -> the whole recorded Blob
    this.running = null;
    this.lastId = this.now();
  }

  async load() {
    this.items = await this.storage.listItems();
    for (const item of this.items) {
      if (item.state === "recording") await this._closeInterruptedRecording(item);
      else if (item.state === "uploading") await this._set(item, { state: "failed", error: "interrupted" });
    }
    this.items = this.items.filter((item) => item.state !== "gone");
    this.onChange();
    return this.items;
  }

  async _closeInterruptedRecording(item) {
    const slices = await this.storage.getSlices(item.id);
    if (!slices.length) {
      await this.storage.deleteItem(item.id);
      item.state = "gone";
      return;
    }
    const size = slices.reduce((total, slice) => total + slice.size, 0);
    await this._set(item, {
      state: "failed", error: "interrupted", size, plan: chunkPlan(size),
      minutes: Math.max(1 / 60, slices.length / 60), // one slice a second
    });
  }

  nextId() {
    this.lastId = Math.max(this.lastId + 1, this.now());
    return this.lastId;
  }

  async _set(item, changes) {
    Object.assign(item, changes);
    await this.storage.putItem(item);
    this.onChange();
  }

  async enqueue(item, file) {
    const entry = { done: {}, server: null, error: null, warning: null, ...item, state: "waiting" };
    if (file) this.files.set(entry.id, file);
    this.items.push(entry);
    await this.storage.putItem(entry);
    this.onChange();
    this.run();
    return entry;
  }

  // ---- reading what is left to send ----

  unsent() { return this.items.filter((item) => item.state !== "sent"); }
  failed() { return this.items.find((item) => item.state === "failed") ?? null; }

  // ---- the loop ----

  run() {
    if (!this.running) this.running = this._drain().finally(() => { this.running = null; });
    return this.running;
  }

  async _drain() {
    for (;;) {
      if (this.failed()) return; // a failed part holds the later ones back, whatever was sent stays sent
      const item = this.items.find((i) => i.state === "waiting");
      if (!item) return;
      await this._send(item);
    }
  }

  async _send(item) {
    await this._set(item, { state: "uploading", error: null });
    try {
      await this._sendSteps(item);
    } catch (error) {
      const code = error instanceof ApiError ? error.code : error.code ?? "network";
      await this._set(item, { state: "failed", error: code });
      return;
    }
    await this._set(item, { state: "sent", error: null });
    // Only now, with the server's yes in hand, is the local copy let go.
    await this.storage.deleteSlices(item.id);
    await this.storage.deleteItem(item.id);
    this.blobs.delete(item.id);
    this.files.delete(item.id);
    this.links.delete(item.id);
  }

  async _retry(operation, { evenWhenHidden = false } = {}) {
    for (let attempt = 0; ; attempt += 1) {
      if (!evenWhenHidden) await this.whenActive();
      try {
        return await operation();
      } catch (error) {
        if (!isRetryable(error) || attempt >= MAX_RETRIES) throw error;
        await this.sleep(BACKOFF_MS[attempt]);
      }
    }
  }

  async _sendSteps(item) {
    let restarts = 0;
    for (;;) {
      try {
        await this._uploadChunks(item);
        const etags = Array.from({ length: item.plan.chunks }, (_, i) => item.done[i + 1]);
        await this._retry(() => this.api.complete(item.recipe_id, item.server.part_number, etags));
        return;
      } catch (error) {
        const resync = error instanceof ApiError && (error.code === "upload_gone" || error.code === "upload_incomplete");
        if (!resync || restarts >= 1) throw error;
        restarts += 1;
        if (error.code === "upload_gone") await this._startPartAgain(item);
        else {
          this.links.delete(item.id); // ask S3 what it really holds
          await this._set(item, { done: {} });
        }
      }
    }
  }

  async _startPartAgain(item) {
    try {
      await this.api.discardLast(item.recipe_id); // this part is the last one on the server
    } catch (error) {
      if (!(error instanceof ApiError && error.code === "no_part")) throw error;
    }
    this.links.delete(item.id);
    await this._set(item, { server: null, done: {} });
  }

  async _uploadChunks(item) {
    if (!item.server) {
      const answer = await this._retry(() => this.api.createPart(item.recipe_id, {
        kind: item.kind, extension: item.extension, minutes: item.minutes,
        chunks: item.plan.chunks, recorded_at: item.recorded_at,
      }));
      this.links.set(item.id, { urls: answer.upload_urls, at: this.now() });
      await this._set(item, { server: { part_number: answer.part_number }, warning: answer.warning ?? null });
    } else if (!this.links.has(item.id)) {
      await this._refreshLinks(item); // after a reload, or after a long wait
    }
    for (let chunk = 1; chunk <= item.plan.chunks; chunk += 1) {
      if (item.done[chunk]) continue;
      if (this.now() - this.links.get(item.id).at > LINK_LIFETIME_MS) await this._refreshLinks(item);
      if (item.done[chunk]) continue;
      const body = await this._chunk(item, chunk);
      const etag = await this._retry(async () => {
        try {
          return await this.put(this.links.get(item.id).urls[chunk - 1], body, (sent) => this.onChange({ item, chunk, sent }));
        } catch (error) {
          if (error.status === 403 || error.status === 404) await this._refreshLinks(item); // link ran out, or S3 lost the upload
          throw error;
        }
      });
      await this._set(item, { done: { ...item.done, [chunk]: etag } });
    }
  }

  async _refreshLinks(item) {
    const answer = await this._retry(() => this.api.resume(item.recipe_id, item.server.part_number, item.plan.chunks));
    const held = {};
    for (const piece of answer.uploaded) held[piece.chunk] = piece.etag; // S3's own list is the truth
    this.links.set(item.id, { urls: answer.upload_urls, at: this.now() });
    await this._set(item, { done: held });
  }

  async _chunk(item, chunk) {
    let whole = this.blobs.get(item.id);
    if (!whole) {
      if (item.source === "file") {
        whole = this.files.get(item.id);
        if (!whole) throw Object.assign(new Error("file_needed"), { code: "file_needed" });
      } else {
        whole = new Blob(await this.storage.getSlices(item.id));
      }
      this.blobs.set(item.id, whole);
    }
    const { chunkSize } = item.plan;
    return whole.slice((chunk - 1) * chunkSize, chunk * chunkSize);
  }

  // ---- what she can do ----

  async retry(itemId) {
    const item = this.items.find((i) => i.id === itemId);
    if (!item || item.state !== "failed") return;
    await this._set(item, { state: "waiting", error: null });
    return this.run();
  }

  // She picked the file again after a reload. It must be the same one.
  async attachFile(itemId, file) {
    const item = this.items.find((i) => i.id === itemId);
    if (!item || item.source !== "file" || !sameFile(item.fileMeta, file)) return false;
    this.files.set(itemId, file);
    return true;
  }

  needsFile(item) { return item.source === "file" && !this.files.has(item.id); }

  // Deletes the one part that was not sent. Sent parts are not touched, here or on the server.
  async discard(itemId) {
    const item = this.items.find((i) => i.id === itemId);
    if (!item || item.state === "sent" || item.state === "uploading") return false;
    if (item.server) await this._retry(() => this.api.discardLast(item.recipe_id)); // it is the last part there
    await this.storage.deleteSlices(item.id);
    await this.storage.deleteItem(item.id);
    this.items = this.items.filter((i) => i !== item);
    this.blobs.delete(item.id);
    this.files.delete(item.id);
    this.links.delete(item.id);
    this.onChange();
    this.run(); // the parts behind it go on
    return true;
  }

  // The server now counts the parts it has, so here they would be counted twice. Unsent parts stay.
  forgetSent() { this.items = this.items.filter((item) => item.state !== "sent"); }

  // Everything of this recording that is still on this phone (the whole recording was discarded).
  async forgetAll() {
    for (const item of this.items) {
      await this.storage.deleteSlices(item.id);
      await this.storage.deleteItem(item.id);
    }
    this.items = [];
    this.blobs.clear();
    this.files.clear();
    this.links.clear();
    this.onChange();
  }

  // Finish waits for every part to be on the server. It says plainly when it cannot.
  async finish(recipeId) {
    await this.run();
    const stuck = this.failed();
    if (stuck) return { ok: false, stuck };
    if (this.items.some((i) => i.state !== "sent")) return { ok: false, stuck: null };
    try {
      // One tiny request that she has already asked for. Waiting for a hidden tab to come back
      // would lose it if she closes the page instead.
      await this._retry(() => this.api.finish(recipeId), { evenWhenHidden: true });
    } catch (error) {
      return { ok: false, stuck: null, error: error instanceof ApiError ? error.code : "network" };
    }
    return { ok: true };
  }
}

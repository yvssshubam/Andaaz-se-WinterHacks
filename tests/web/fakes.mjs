// A fake server and a fake S3 for the upload engine tests. No network, no AWS.
import { ApiError, MemoryStorageForTests } from "./fakes_storage.mjs";
export { ApiError };

export class FakeServer {
  constructor() {
    this.parts = []; // { number, chunks: Map(chunk -> {etag,size}), complete, gone }
    this.calls = [];
    this.failNext = {}; // method name -> list of errors to throw, one per call
    this.putFailures = new Map(); // chunk -> remaining failures (Infinity for always)
    this.putStatus = new Map(); // chunk -> status of the failure (default none)
    this.finished = false;
  }
  _maybeFail(name) {
    const queue = this.failNext[name];
    if (queue && queue.length) {
      const error = queue.shift();
      if (error) throw error;
    }
  }
  api = {
    createPart: async (recipeId, body) => {
      this.calls.push(["createPart", body]);
      this._maybeFail("createPart");
      const number = this.parts.length + 1;
      this.parts.push({ number, chunks: new Map(), complete: false, gone: false, planned: body.chunks });
      return { part_number: number, upload_urls: Array.from({ length: body.chunks }, (_, i) => `u/${number}/${i + 1}`) };
    },
    resume: async (recipeId, number, chunks) => {
      this.calls.push(["resume", number]);
      this._maybeFail("resume");
      const part = this.parts[number - 1];
      if (part.gone) throw new ApiError(410, "upload_gone");
      return {
        uploaded: [...part.chunks].map(([chunk, v]) => ({ chunk, etag: v.etag, size: v.size })),
        upload_urls: Array.from({ length: chunks }, (_, i) => `u/${number}/${i + 1}`),
      };
    },
    complete: async (recipeId, number, etags) => {
      this.calls.push(["complete", number]);
      this._maybeFail("complete");
      const part = this.parts[number - 1];
      part.complete = true;
      part.etags = etags;
    },
    discardLast: async () => {
      this.calls.push(["discardLast"]);
      this._maybeFail("discardLast");
      if (!this.parts.length) throw new ApiError(404, "no_part");
      this.parts.pop();
    },
    finish: async () => {
      this.calls.push(["finish"]);
      this._maybeFail("finish");
      this.finished = true;
    },
  };
  put = async (url, blob) => {
    const [, number, chunk] = url.split("/").map(Number);
    this.calls.push(["put", number, chunk]);
    const left = this.putFailures.get(chunk) ?? 0;
    if (left > 0) {
      this.putFailures.set(chunk, left - 1);
      throw Object.assign(new Error("network"), { status: this.putStatus.get(chunk) });
    }
    const part = this.parts[number - 1];
    if (!part || part.gone) throw Object.assign(new Error("no such upload"), { status: 404 });
    const etag = `etag-${number}-${chunk}`;
    part.chunks.set(chunk, { etag, size: blob.size });
    return etag;
  };
  count(name) { return this.calls.filter((c) => c[0] === name).length; }
}

export function itemFor(id, { size = 20 * 1024 * 1024, source = "slices", extension = "webm", kind = "recorded" } = {}) {
  return {
    id, recipe_id: "r".repeat(32), kind, extension, minutes: 9, recorded_at: null, size, source,
    plan: { chunkSize: 8 * 1024 * 1024, chunks: Math.ceil(size / (8 * 1024 * 1024)) },
    fileMeta: source === "file" ? { name: "a.mp4", size, lastModified: 5 } : null,
  };
}

export { MemoryStorageForTests };

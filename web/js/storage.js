// Local copies that survive a reload: items (one per part) and their recorded slices.
// A recorded part is written here while it is being recorded, and kept until the server has
// confirmed the part with /complete. Two versions with one interface: IndexedDB for the browser,
// memory for tests.

export class MemoryStorage {
  constructor() {
    this.items = new Map();
    this.slices = new Map();
    this.freeBytes = Infinity;
  }
  async putItem(item) { this.items.set(item.id, structuredClone(item)); }
  async listItems() { return [...this.items.values()].map((i) => structuredClone(i)).sort((a, b) => a.id - b.id); }
  async deleteItem(id) { this.items.delete(id); }
  async putSlice(itemId, index, blob) {
    if (blob.size > this.freeBytes) throw Object.assign(new Error("full"), { name: "QuotaExceededError" });
    this.freeBytes -= blob.size;
    const list = this.slices.get(itemId) ?? [];
    list[index] = blob;
    this.slices.set(itemId, list);
  }
  async getSlices(itemId) { return (this.slices.get(itemId) ?? []).filter(Boolean); }
  async deleteSlices(itemId) { this.slices.delete(itemId); }
  async estimate() { return { usage: 0, quota: Infinity }; }
}

const DATABASE = "andaaz-uploads";

function requestResult(request) {
  return new Promise((resolve, reject) => {
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

export class IndexedDbStorage {
  constructor(factory = globalThis.indexedDB) {
    this.opened = new Promise((resolve, reject) => {
      const request = factory.open(DATABASE, 1);
      request.onupgradeneeded = () => {
        request.result.createObjectStore("items", { keyPath: "id" });
        request.result.createObjectStore("slices"); // key: [itemId, index]
      };
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error);
    });
  }
  async _store(name, mode = "readonly") {
    const db = await this.opened;
    return db.transaction(name, mode).objectStore(name);
  }
  async putItem(item) { await requestResult((await this._store("items", "readwrite")).put(item)); }
  async listItems() {
    const all = await requestResult((await this._store("items")).getAll());
    return all.sort((a, b) => a.id - b.id);
  }
  async deleteItem(id) { await requestResult((await this._store("items", "readwrite")).delete(id)); }
  async putSlice(itemId, index, blob) {
    await requestResult((await this._store("slices", "readwrite")).put(blob, [itemId, index]));
  }
  async getSlices(itemId) {
    const range = IDBKeyRange.bound([itemId, 0], [itemId, Number.MAX_SAFE_INTEGER]);
    return requestResult((await this._store("slices")).getAll(range));
  }
  async deleteSlices(itemId) {
    const range = IDBKeyRange.bound([itemId, 0], [itemId, Number.MAX_SAFE_INTEGER]);
    await requestResult((await this._store("slices", "readwrite")).delete(range));
  }
  async estimate() { return navigator.storage?.estimate ? navigator.storage.estimate() : { usage: 0, quota: Infinity }; }
}

// Warn before recording starts, not after: less than this much room, or more than 80 percent used.
export const MIN_FREE_BYTES = 500 * 1024 * 1024;
export async function spaceIsLow(storage) {
  const { usage = 0, quota = Infinity } = await storage.estimate();
  if (!Number.isFinite(quota)) return false;
  return quota - usage < MIN_FREE_BYTES || usage / quota > 0.8;
}

import assert from "node:assert/strict";
import { test } from "node:test";
import { BACKOFF_MS, UploadQueue, chunkPlan } from "../../web/js/queue.js";
import { MemoryStorage } from "../../web/js/storage.js";
import { ApiError, FakeServer, itemFor } from "./fakes.mjs";

function setup() {
  const server = new FakeServer();
  const storage = new MemoryStorage();
  const sleeps = [];
  let clock = 1_000_000;
  const make = () => new UploadQueue({
    storage, api: server.api, put: server.put, sleep: async (ms) => { sleeps.push(ms); },
    now: () => clock,
  });
  return { server, storage, sleeps, queue: make(), make, advance: (ms) => { clock += ms; } };
}

async function recorded(queue, storage, id, size = 20 * 1024 * 1024) {
  const slices = [new Blob([new Uint8Array(size / 2)]), new Blob([new Uint8Array(size / 2)])];
  await storage.putSlice(id, 0, slices[0]);
  await storage.putSlice(id, 1, slices[1]);
  return queue.enqueue(itemFor(id, { size }));
}

const settle = (queue) => queue.run();

test("parts go up one after another, in the order they were made", async () => {
  const { queue, storage, server } = setup();
  await recorded(queue, storage, 1);
  await recorded(queue, storage, 2);
  await settle(queue);
  assert.deepEqual(server.calls.filter((c) => c[0] === "complete").map((c) => c[1]), [1, 2]);
  const firstComplete = server.calls.findIndex((c) => c[0] === "complete");
  const secondCreate = server.calls.findIndex((c, i) => c[0] === "createPart" && i > 0);
  assert.ok(firstComplete < secondCreate, "part 2 is not created before part 1 is confirmed");
});

test("the local copy is kept until the server has confirmed the part", async () => {
  const { queue, storage, server } = setup();
  let keptAtComplete = null;
  const original = server.api.complete;
  server.api.complete = async (...args) => {
    keptAtComplete = { slices: (await storage.getSlices(1)).length, item: (await storage.listItems()).length };
    return original(...args);
  };
  await recorded(queue, storage, 1);
  await settle(queue);
  assert.deepEqual(keptAtComplete, { slices: 2, item: 1 });
  assert.equal((await storage.getSlices(1)).length, 0);
  assert.equal((await storage.listItems()).length, 0);
});

test("the local copy stays when /complete fails", async () => {
  const { queue, storage, server } = setup();
  server.failNext.complete = [new ApiError(500, "boom"), new ApiError(500, "boom"), new ApiError(500, "boom"), new ApiError(500, "boom")];
  await recorded(queue, storage, 1);
  await settle(queue);
  assert.equal(queue.failed().id, 1);
  assert.equal((await storage.getSlices(1)).length, 2);
  assert.equal((await storage.listItems()).length, 1);
});

test("after 3 retries with waiting in between it stops and says failed", async () => {
  const { queue, storage, server, sleeps } = setup();
  server.putFailures.set(2, Infinity);
  await recorded(queue, storage, 1);
  await settle(queue);
  assert.equal(queue.failed().state, "failed");
  assert.equal(server.calls.filter((c) => c[0] === "put" && c[2] === 2).length, 4); // the try and 3 retries
  assert.deepEqual(sleeps, BACKOFF_MS);
});

test("retry continues from what was sent: no new part, no chunk sent twice, nothing re-recorded", async () => {
  const { queue, storage, server } = setup();
  server.putFailures.set(2, Infinity);
  await recorded(queue, storage, 1);
  await settle(queue);
  assert.deepEqual(Object.keys(queue.failed().done), ["1"]);
  server.putFailures.set(2, 0);
  await queue.retry(1);
  assert.equal(server.count("createPart"), 1);
  assert.equal(server.calls.filter((c) => c[0] === "put" && c[2] === 1).length, 1);
  assert.equal(server.parts[0].complete, true);
  assert.equal(queue.items[0].state, "sent");
});

test("an answer like 'over 60 minutes' is not tried again", async () => {
  const { queue, storage, server, sleeps } = setup();
  server.failNext.createPart = [new ApiError(422, "over_60_minutes")];
  await recorded(queue, storage, 1);
  await settle(queue);
  assert.equal(queue.failed().error, "over_60_minutes");
  assert.deepEqual(sleeps, []);
});

test("a link that ran out is replaced and the chunk goes again", async () => {
  const { queue, storage, server } = setup();
  server.putFailures.set(1, 1);
  server.putStatus.set(1, 403);
  await recorded(queue, storage, 1);
  await settle(queue);
  assert.equal(server.count("resume"), 1);
  assert.equal(queue.items[0].state, "sent");
});

test("links older than ten minutes are renewed before the next chunk", async () => {
  const { queue, storage, server, advance } = setup();
  const original = server.put;
  server.put = async (...args) => { advance(11 * 60 * 1000); return original(...args); };
  queue.put = server.put;
  await recorded(queue, storage, 1);
  await settle(queue);
  assert.ok(server.count("resume") >= 1);
  assert.equal(queue.items[0].state, "sent");
});

test("S3 forgetting an unfinished upload starts that part again from the saved copy", async () => {
  const { queue, storage, server } = setup();
  server.putFailures.set(2, 4);
  await recorded(queue, storage, 1);
  await settle(queue);
  server.parts[0].gone = true;
  server.putFailures.set(2, 0);
  await queue.retry(1);
  assert.equal(server.count("discardLast"), 1);
  assert.equal(server.count("createPart"), 2);
  assert.equal(server.parts.length, 1);
  assert.equal(server.parts[0].complete, true);
});

test("a failed part holds back the later ones but never touches the ones already sent", async () => {
  const { queue, storage, server } = setup();
  await recorded(queue, storage, 1);
  await settle(queue);
  const sentSnapshot = JSON.stringify([...server.parts[0].chunks]);
  server.putFailures.set(1, Infinity);
  await recorded(queue, storage, 2);
  await recorded(queue, storage, 3);
  await settle(queue);
  assert.equal(queue.items.find((i) => i.id === 2).state, "failed");
  assert.equal(queue.items.find((i) => i.id === 3).state, "waiting");
  assert.equal(server.parts[0].complete, true);
  assert.equal(JSON.stringify([...server.parts[0].chunks]), sentSnapshot);
  assert.equal(server.count("discardLast"), 0);
});

test("discarding a failed part deletes only it; sent parts and later parts are kept", async () => {
  const { queue, storage, server } = setup();
  await recorded(queue, storage, 1);
  await settle(queue);
  server.putFailures.set(1, 4); // part 2 fails once, completely
  await recorded(queue, storage, 2);
  await recorded(queue, storage, 3);
  await settle(queue);
  assert.equal(server.parts.length, 2);
  server.putFailures.set(1, 0);
  assert.equal(await queue.discard(2), true);
  await queue.run();
  assert.equal(server.count("discardLast"), 1); // part 2 had reached the server
  assert.equal(server.parts[0].complete, true);
  assert.equal(server.parts.length, 2); // old part 2 gone, the former part 3 took its place
  assert.equal(server.parts[1].complete, true);
  assert.equal((await storage.getSlices(2)).length, 0);
});

test("a part that never reached the server is deleted on this phone only", async () => {
  const { queue, storage, server } = setup();
  server.failNext.createPart = [new ApiError(422, "over_60_minutes")];
  await recorded(queue, storage, 1);
  await settle(queue);
  assert.equal(queue.items[0].server, null);
  await queue.discard(1);
  assert.equal(server.count("discardLast"), 0);
  assert.equal(queue.items.length, 0);
  assert.equal((await storage.listItems()).length, 0);
});

test("a failed discard keeps the part so nothing is lost silently", async () => {
  const { queue, storage, server } = setup();
  server.putFailures.set(1, Infinity);
  await recorded(queue, storage, 1);
  await settle(queue);
  server.failNext.discardLast = Array(4).fill(new ApiError(503, "x"));
  await assert.rejects(queue.discard(1));
  assert.equal(queue.items.length, 1);
  assert.equal((await storage.getSlices(1)).length, 2);
});

test("after a reload an interrupted upload shows as not sent and resumes from S3's list", async () => {
  const { queue, storage, server, make } = setup();
  server.putFailures.set(2, Infinity);
  await recorded(queue, storage, 1);
  await settle(queue); // chunk 1 is on S3
  const again = make();
  await again.load();
  assert.equal(again.items[0].state, "failed");
  server.putFailures.set(2, 0);
  await again.retry(1);
  assert.equal(server.calls.filter((c) => c[0] === "put" && c[2] === 1).length, 1);
  assert.equal(server.count("createPart"), 1);
  assert.equal(server.parts[0].complete, true);
});

test("a recording cut off by a crash is kept and offered again", async () => {
  const { storage, make } = setup();
  await storage.putItem({ ...itemFor(7), state: "recording", plan: null, size: 0 });
  await storage.putSlice(7, 0, new Blob([new Uint8Array(1000)]));
  await storage.putSlice(7, 1, new Blob([new Uint8Array(500)]));
  await storage.putItem({ ...itemFor(8), state: "recording", plan: null, size: 0 }); // nothing was written
  const queue = make();
  await queue.load();
  assert.deepEqual(queue.items.map((i) => [i.id, i.state, i.error, i.size]), [[7, "failed", "interrupted", 1500]]);
  assert.equal((await storage.listItems()).length, 1);
});

test("an uploaded file must be picked again after a reload, and must be the same file", async () => {
  const { queue, storage, server, make } = setup();
  const file = Object.assign(new Blob([new Uint8Array(20 * 1024 * 1024)]), { name: "a.mp4", lastModified: 5 });
  server.putFailures.set(2, Infinity);
  await queue.enqueue(itemFor(1, { source: "file", extension: "mp4", kind: "whole" }), file);
  await settle(queue);
  const again = make();
  await again.load();
  assert.equal(again.needsFile(again.items[0]), true);
  await again.retry(1);
  assert.equal(again.items[0].error, "file_needed");
  const other = Object.assign(new Blob([new Uint8Array(20 * 1024 * 1024)]), { name: "b.mp4", lastModified: 5 });
  assert.equal(await again.attachFile(1, other), false);
  assert.equal(await again.attachFile(1, file), true);
  server.putFailures.set(2, 0);
  await again.retry(1);
  assert.equal(server.count("createPart"), 1);
  assert.equal(server.parts[0].complete, true);
});

test("finish waits for the parts, then finishes", async () => {
  const { queue, storage, server } = setup();
  await recorded(queue, storage, 1);
  await recorded(queue, storage, 2);
  const result = await queue.finish("r".repeat(32));
  assert.deepEqual(result, { ok: true });
  assert.equal(server.finished, true);
  assert.equal(server.parts.every((p) => p.complete), true);
});

test("finish with a stuck part stops and names it, never waiting forever", async () => {
  const { queue, storage, server } = setup();
  server.putFailures.set(1, Infinity);
  await recorded(queue, storage, 1);
  const result = await queue.finish("r".repeat(32));
  assert.equal(result.ok, false);
  assert.equal(result.stuck.id, 1);
  assert.equal(server.finished, false);
});

test("finish itself stops after its retries too", async () => {
  const { queue, storage, server, sleeps } = setup();
  server.failNext.finish = Array(5).fill(new ApiError(503, "x"));
  await recorded(queue, storage, 1);
  const result = await queue.finish("r".repeat(32));
  assert.deepEqual([result.ok, result.stuck, result.error], [false, null, "x"]);
  assert.equal(sleeps.length, 3);
});

test("chunk sizes keep a long upload inside the server's chunk limit", () => {
  assert.deepEqual(chunkPlan(1), { chunkSize: 8 * 1024 * 1024, chunks: 1 });
  assert.equal(chunkPlan(8 * 1024 * 1024).chunks, 1);
  assert.equal(chunkPlan(8 * 1024 * 1024 + 1).chunks, 2);
  for (const gigabytes of [1, 4, 9, 16]) {
    const plan = chunkPlan(gigabytes * 1024 ** 3);
    assert.ok(plan.chunks <= 190 && plan.chunkSize >= 8 * 1024 * 1024);
  }
});

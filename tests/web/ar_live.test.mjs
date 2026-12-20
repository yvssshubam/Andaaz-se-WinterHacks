// The live capture's parts that need no phone: a whole run through run.js on made-up katoris,
// and edges.js with the real OpenCV.js when scripts/fetch_opencv.py has fetched it.
import assert from "node:assert/strict";
import { existsSync } from "node:fs";
import { createRequire } from "node:module";
import { test } from "node:test";
import { lensFromProjection } from "../../web/setup/ar/camera.js";
import { edgeChains } from "../../web/setup/ar/edges.js";
import { CaptureRun } from "../../web/setup/ar/run.js";
import { captureOf, onCounter, PICTURE, projectionMatrix, realVolume } from "./ar_synthetic.mjs";

const lens = lensFromProjection(projectionMatrix(), PICTURE.width, PICTURE.height);
const opencvPath = new URL("../../web/vendor/opencv.js", import.meta.url);

test("frames fed one by one end in a range that holds what the katori takes", () => {
  const vessel = onCounter("straight katori", undefined, 25);
  // 12 still frames for the picture to take itself, then the move back
  const moving = captureOf(vessel, 1, { frames: 30, outline: true });
  const still = Array.from({ length: 12 }, () => captureOf(vessel, 1, { frames: 30, shakeCm: 0, driftCm: 0 })[0]);
  const frames = [...still, ...moving].map((frame, i) => ({
    ...frame, lens, timeMs: i * 100, tracking: true, blurry: false, glareShare: 0,
  }));
  const run = new CaptureRun(vessel.kind);
  let result = null;
  for (const frame of frames) result ??= run.see(frame).result;
  assert.ok(result, "the capture ended");
  assert.equal(result.state, "approximate", result.problem);
  const millilitres = realVolume(vessel);
  assert.ok(result.low <= millilitres && millilitres <= result.high, `${result.low} to ${result.high}, real ${millilitres}`);
});

test("OpenCV.js turns a picture of a disc into a chain round its edge", { skip: !existsSync(opencvPath) && "run scripts/fetch_opencv.py" }, async () => {
  let cv = createRequire(import.meta.url)("../../web/vendor/opencv.js");
  if (typeof cv.then === "function") cv = await new Promise((done) => cv.then((ready) => { delete ready.then; done(ready); }));
  else if (!cv.Mat) await new Promise((done) => { cv.onRuntimeInitialized = done; });
  const [width, height] = [200, 300];
  const rgba = new Uint8Array(width * height * 4).fill(40);
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) if (Math.hypot(x - 100, y - 150) < 60) rgba.fill(200, 4 * (y * width + x), 4 * (y * width + x) + 3);
  }
  const { chains, blurry, glareShare } = edgeChains(cv, rgba, width, height);
  const longest = chains.sort((a, b) => b.length - a.length)[0];
  for (const [x, y] of longest) assert.ok(Math.abs(Math.hypot(x - 100, y - 150) - 60) < 3, `${x},${y}`);
  assert.ok(longest.length > 300);
  assert.equal(glareShare, 0);
  assert.equal(typeof blurry, "boolean");
});

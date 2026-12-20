// The AR geometry core on made-up katoris (ar_synthetic.mjs draws them without using this code).
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { test } from "node:test";
import { lensFromProjection, project, tiltOfPose, tiltOfSensor, upInCamera } from "../../web/setup/ar/camera.js";
import { fitEllipse, pointOn } from "../../web/setup/ar/ellipse.js";
import { CaptureGuide, firstHint, ovalAgrees, tiltDot } from "../../web/setup/ar/guide.js";
import { measure, readFrame } from "../../web/setup/ar/measure.js";
import { sizeFromMove, TRACKING_ERROR, widthRange } from "../../web/setup/ar/moveback.js";
import { captureResult } from "../../web/setup/ar/result.js";
import { findRim, rimPose } from "../../web/setup/ar/rim.js";
import { shapeFromOutline, shapeNumber } from "../../web/setup/ar/shape.js";
import { UTENSILS } from "../../web/setup/ar/utensils.js";
import {
  captureOf, edgesOf, onCounter, orientation, phoneAt, photographer, PICTURE, projectionMatrix, random, realVolume,
  rimMiddle, VESSELS,
} from "./ar_synthetic.mjs";

const lens = lensFromProjection(projectionMatrix(), PICTURE.width, PICTURE.height);
const near = (value, wanted, within, what = "") =>
  assert.ok(Math.abs(value - wanted) <= within, `${what} ${value}, wanted ${wanted} within ${within}`);
const holds = (range, value, what = "") =>
  assert.ok(range.low <= value && value <= range.high, `${what}: ${range.low} to ${range.high} must hold ${value}`);

// ---- ovals ----

test("an oval is found from a shaky half of it, where a plain fit comes out too small", () => {
  const real = { cx: 360, cy: 640, a: 190, b: 118, angle: 0.2 };
  const chance = random(3);
  const half = Array.from({ length: 150 }, (_, i) => pointOn(real, 0.3 + (i / 150) * Math.PI))
    .map(([x, y]) => [x + 0.5 * chance.bell(), y + 0.5 * chance.bell()]);
  const found = fitEllipse(half);
  near(found.a, real.a, 1.5, "long half axis");
  near(found.b, real.b, 1.5, "short half axis");
  near(found.cx, real.cx, 1.5, "middle");
});

test("a straight table edge is never read as an oval", () => {
  assert.equal(fitEllipse(Array.from({ length: 50 }, (_, i) => [i * 4, 100 + i])), null);
});

// ---- the camera and the angle ----

test("the focal length from WebXR's matrix puts points where the full matrix puts them", () => {
  const upright = { orientation: { x: 0, y: 0, z: 0, w: 1 }, position: [0, 0, 0] };
  for (const point of [[0, 0, -30], [5, 2, -25], [-7, -9, -60]]) {
    const book = photographer(upright)(point);
    project(lens, point).forEach((value, i) => near(value, book[i], 1e-6, "pixel"));
  }
});

test("the tilt is 0 level and 90 straight down, from the AR pose and from the motion sensor", () => {
  for (const tilt of [0, 30, 45, 90]) near(tiltOfPose(orientation(tilt, 70, 0)), tilt, 1e-4, "pose");
  near(tiltOfPose(orientation(37, 20, 25)), 37, 1e-6, "rolling the phone sideways does not change the tilt");
  near(tiltOfSensor(90, 0), 0, 1e-6, "upright");
  near(tiltOfSensor(0, 0), 90, 1e-6, "flat");
  near(tiltOfSensor(55, 0), 35, 1e-6, "in the band");
  assert.ok(tiltOfSensor(120, 0) < 0, "looking up");
});

test("the rim's oval gives the same angle and distance as the real phone, with no help from the sensor", () => {
  const katori = onCounter("straight katori");
  for (const tilt of [30, 37, 45]) {
    const phone = phoneAt(rimMiddle(katori), 25, tilt);
    const chains = edgesOf(katori, phone, random(tilt), { outline: false });
    const up = upInCamera(phone.orientation);
    const pose = rimPose(lens, findRim(chains, { lens, up }).ellipse, up);
    near(pose.ovalTiltDeg, tilt, 1.5, "angle from the oval");
    near(Math.hypot(...pose.centre), 25 / katori.half, 0.06, "distance in half rim widths");
  }
});

// ---- finding the rim ----

function rimOf(name, options = {}, others = []) {
  const vessel = onCounter(name, options.place, options.heading);
  const phone = phoneAt(rimMiddle(onCounter(name)), options.away ?? 25, 37);
  const chance = random(options.seed ?? 5);
  const chains = [vessel, ...others].flatMap((v) => edgesOf(v, phone, chance, options));
  const up = upInCamera(phone.orientation);
  const rim = findRim(chains, { lens, up, round: UTENSILS[vessel.kind].round });
  const photo = photographer(phone);
  const real = fitEllipse(Array.from({ length: 60 }, (_, k) => {
    const turn = (k / 30) * Math.PI;
    return photo([vessel.place[0] + vessel.half * Math.cos(turn), vessel.place[1] + vessel.height, vessel.place[2] + vessel.half * Math.sin(turn)]);
  }));
  return { rim, real, chains, up };
}

test("the outer edge of the rim is found among glare gaps, the inner edge, the inside bottom, the wall and clutter", () => {
  for (const seed of [1, 2, 3, 4]) {
    const { rim, real } = rimOf("pressed steel katori", { seed, glare: 0.3, clutter: 6 });
    near(rim.ellipse.a, real.a, 0.01 * real.a, `seed ${seed} width`);
    near(rim.ellipse.cx, real.cx, 2, "middle across");
    near(rim.ellipse.cy, real.cy, 2, "middle down");
  }
});

test("with two katoris in view, the one nearest the middle is taken", () => {
  const { rim, real } = rimOf("small deep katori", { away: 32 }, [onCounter("small deep katori", [12, -30, -46])]);
  near(rim.ellipse.cx, real.cx, 3, "middle");
});

test("no katori in view means no rim, not some oval made of scratches", () => {
  const chance = random(9);
  const scratches = Array.from({ length: 12 }, () => {
    const [x, y, angle] = [chance.next() * 720, chance.next() * 1280, chance.next() * 3];
    return Array.from({ length: 90 }, (_, k) => [x + 2 * k * Math.cos(angle), y + 2 * k * Math.sin(angle)]);
  });
  assert.equal(findRim(scratches, { lens, up: upInCamera(orientation(37)) }), null);
});

test("a rim that runs off the picture says so", () => {
  const { rim } = rimOf("straight katori", { place: [10.5, -30, -40], glare: 0 });
  assert.equal(rim.cutOff, true);
});

// ---- the real size, from moving back ----

// toRim for a katori of this half width, seen from this far, along one line
const movedBack = (halfWidth, startCm, moveCm, count = 40, change = (p) => p) =>
  Array.from({ length: count }, (_, i) => {
    const away = startCm + (moveCm * i) / (count - 1);
    return change({ position: [0, 0, away], toRim: [0, 0, -away / halfWidth] }, i);
  });

test("the design's example: the same 300 pixels at the start, 20 cm away or 50 cm away", () => {
  const small = sizeFromMove(movedBack(3, 20, 10));
  const big = sizeFromMove(movedBack(7.5, 50, 10));
  near(small.startCm, 20, 0.3, "small katori's start");
  near(big.startCm, 50, 0.7, "big katori's start");
  near(small.halfWidthCm, 3, 1e-6);
  near(big.halfWidthCm, 7.5, 1e-6);
});

test("drifting sideways and frames that followed some other oval do not move the width", () => {
  const chance = random(2);
  const frames = movedBack(5, 22, 12, 45, (frame, i) => {
    const aside = 2 * Math.sin(i / 6);
    const toRim = [-aside / 5, 0, frame.toRim[2]].map((value) => value * (i % 9 === 4 ? 1.7 : 1));
    return { position: [aside, 0, frame.position[2]].map((value) => value + 0.1 * chance.bell()), toRim };
  });
  near(sizeFromMove(frames).halfWidthCm, 5, 0.1, "half width");
});

test("a move too short to measure gives no width, and a short one gives a wider range than a good one", () => {
  assert.equal(sizeFromMove(movedBack(5, 22, 2)).problem, "moved_too_little");
  assert.equal(sizeFromMove(movedBack(5, 22, 0)).problem, "moved_too_little");
  assert.equal(sizeFromMove(movedBack(5, 22, 12, 8)).problem, "too_few_frames");
  const spread = ({ low, high }) => high / low;
  const short = widthRange(sizeFromMove(movedBack(5, 22, 6)));
  const good = widthRange(sizeFromMove(movedBack(5, 22, 12)));
  assert.ok(spread(short) > spread(good) + 0.05);
});

test("even a perfect move gives a range as wide as AR's own possible error, and an unsure one gives none", () => {
  const perfect = widthRange(sizeFromMove(movedBack(5, 22, 12)));
  assert.ok(perfect.low <= 10 * (1 - TRACKING_ERROR) && perfect.high >= 10 * (1 + TRACKING_ERROR));
  assert.equal(widthRange({ halfWidthCm: 5, travelCm: 12, scatter: 0.1 }), null);
});

test("a picture of one oval and a move that followed another are never put together", () => {
  const frames = movedBack(5, 22, 12);
  frames[0] = { ...frames[0], toRim: frames[0].toRim.map((value) => value * 1.6) };
  assert.equal(sizeFromMove(frames, frames[0]).problem, "picture_does_not_match");
});

// ---- the shape, from one picture ----

function shapeOf(name, tilt, options = {}) {
  const vessel = { ...onCounter(name, undefined, options.heading), ...options.change };
  const phone = phoneAt(rimMiddle(vessel), (vessel.half * 2) / 0.45, tilt);
  const chains = edgesOf(vessel, phone, random(options.seed ?? 1), options);
  const up = upInCamera(phone.orientation);
  const kind = UTENSILS[vessel.kind];
  const rim = findRim(chains, { lens, up, round: kind.round });
  const real = realVolume({ ...vessel, skin: 0 }) / (2 * vessel.half) ** 3;
  return { real, shape: shapeFromOutline(chains, { lens, ellipse: rim.ellipse, pose: rimPose(lens, rim.ellipse, up, kind.round), kind }) };
}

test("the shape numbers of the design: straight walls 0.314, and how much a rounder wall holds less", () => {
  near(shapeNumber([0.8, 1, 1, 0, 0.5, 0]), 0.314, 0.001); // 10 cm wide, 4 cm deep
  near(shapeNumber([0.8, 0, 2, 0, 0.5, 0]), 0.209, 0.001); // half an egg: two thirds of it
  near(shapeNumber([0.8, 1, 1, 0.25, 0.5, 0]), 0.314 * 0.75, 0.001); // the foot ring holds nothing
});

test("the shape range holds the real shape: straight, pressed, round, on a foot, a glass, a cup, a spoon", () => {
  for (const [name, tilt] of [
    ["straight katori", 37], ["pressed steel katori", 43], ["round bowl", 33], ["bowl on a foot", 32],
    ["steel glass", 40], ["tea cup", 36], ["big spoon", 31],
  ]) {
    const { shape, real } = shapeOf(name, tilt, { heading: 40 });
    assert.equal(shape.problem, undefined, `${name}: ${shape.problem}`);
    holds(shape, real, name);
    assert.ok(shape.low < shape.high * 0.91, `${name}: always a range`);
  }
});

test("a round bowl and a straight katori of the same width and depth are told apart", () => {
  const round = shapeOf("round bowl", 33).shape;
  const straight = shapeOf("straight katori", 33).shape;
  assert.equal(round.wall, "rounded");
  assert.equal(straight.wall, "straight");
  assert.ok(round.low + round.high < straight.low + straight.high);
});

test("a katori twice the size, seen from twice as far, gives the same shape: the picture knows no centimetres", () => {
  const { at } = VESSELS["straight katori"];
  const twice = { half: 10, height: 8, skin: 0.16, at: (z) => 2 * at(z / 2), place: [3, -60, -80] };
  const one = shapeOf("straight katori", 37, { clutter: 0 }).shape;
  const two = shapeOf("straight katori", 37, { clutter: 0, change: twice }).shape;
  near(two.low, one.low, 0.02, "low");
  near(two.high, one.high, 0.02, "high");
});

test("a wall that cannot be seen is said to be hidden, never guessed", () => {
  for (const [name, tilt] of [["shallow plate", 37], ["wide flared bowl", 45]]) {
    assert.equal(shapeOf(name, tilt, { clutter: 0 }).shape.problem, "wall_hidden", name);
  }
});

test("a see-through glass, where the inside bottom shows too, is not read as a shorter glass", () => {
  const { shape, real } = shapeOf("steel glass", 36, { seeThrough: true });
  holds(shape, real, "glass");
});

// ---- whole captures, through the same code the phone will run ----

function capture(name, seed, options = {}) {
  const vessel = onCounter(name, undefined, 25 * seed);
  const frames = captureOf(vessel, seed, { frames: 30, ...options }).map((frame) => ({ ...frame, lens }));
  let last = null;
  const readings = frames.map((frame) => {
    const reading = readFrame(frame, vessel.kind, last);
    last = reading?.rim.ellipse ?? null;
    return reading;
  });
  const result = measure(vessel.kind, frames[0], readings[0], readings.filter(Boolean).map((reading) => reading.forSize));
  return { result, vessel, readings };
}

test("whole captures: the range holds what the katori really takes, also when AR's centimetre is 4 percent off", () => {
  for (const [name, seed, options] of [
    ["straight katori", 1, { trackingScale: 0.96 }],
    ["pressed steel katori", 2, { trackingScale: 1.04, misread: 0.1 }],
    ["small deep katori", 3, { tiltDeg: 43, levelDeg: -0.8 }],
    ["round bowl", 4, { tiltDeg: 33, trackingScale: 0.97 }],
    ["steel glass", 5, { tiltDeg: 34, levelDeg: 0.7, trackingScale: 1.03 }],
    ["tea cup", 6, { glare: 0.3 }],
  ]) {
    const { result, vessel, readings } = capture(name, seed, options);
    assert.equal(result.state, "approximate", `${name}: ${result.problem}`);
    holds(result, realVolume(vessel), `${name} ml`);
    holds(result.width_cm, 2 * vessel.half, `${name} width`);
    near(result.shape, realVolume({ ...vessel, skin: 0 }) / (2 * vessel.half) ** 3, result.shape_error + 0.0005, `${name} shape`);
    near(readings[0].ovalTiltDeg, readings[0].tiltDeg, 2.5, `${name}: the oval confirms the tilt`);
  }
});

test("standing still gives the shape and no size at all: never a usual katori's size", () => {
  const { result } = capture("straight katori", 7, { moveCm: 0.5 });
  assert.equal(result.state, "shape_known_width_unknown");
  for (const field of ["low", "high", "measure", "source", "width_cm", "depth_cm"]) assert.ok(!(field in result), field);
  assert.ok(result.shape > 0 && result.shape_error > 0);
});

// ---- what she is told ----

const good = (change = {}) => ({
  tracking: true, tiltDeg: 37, surfaceCm: 25, lens, round: true, ovalTiltDeg: 38, blurry: false, glareShare: 0.02,
  rim: { ellipse: { cx: 360, cy: 640, a: 200, b: 120, angle: 0 }, cutOff: false }, position: [0, 0, 0], timeMs: 0, ...change,
});
const rimAt = (change) => ({ rim: { cutOff: false, ellipse: { cx: 360, cy: 640, a: 200, b: 120, angle: 0, ...change } } });

test("the tilt band is 30 to 45 degrees, and the dot is green only inside it", () => {
  assert.deepEqual([29.9, 30, 37, 45, 45.1].map((tilt) => tiltDot(tilt).green), [false, true, true, true, false]);
  assert.ok(tiltDot(-20).place === 0 && tiltDot(95).place === 1);
});

test("each thing that is wrong gets its own hint, the angle first", () => {
  assert.equal(firstHint(good()), null);
  for (const [change, hint] of [
    [{ tracking: false }, "needs_cloth"],
    [{ tiltDeg: 60 }, "tilt_a_little"],
    [{ tiltDeg: 20 }, "from_above"],
    [{ tiltDeg: 60, rim: null }, "tilt_a_little"],
    [{ tiltDeg: NaN }, "hold_still"],
    [{ blurry: true }, "hold_still"],
    [{ glareShare: 0.4 }, "glare"],
    [{ rim: null }, "show_the_rim"],
    [rimAt({ a: 90, b: 55 }), "closer"],
    [rimAt({ a: 300, b: 180 }), "a_bit_back"],
    [{ rim: { ...good().rim, cutOff: true } }, "a_bit_back"],
    [rimAt({ cx: 560 }), "to_the_lines"],
  ]) assert.equal(firstHint(good(change)), hint, JSON.stringify(change).slice(0, 80));
});

test("the oval's flatness is a second check: an oval that does not fit the tilt is never taken", () => {
  assert.equal(ovalAgrees(good({ ovalTiltDeg: 39 })), true);
  assert.equal(firstHint(good({ ovalTiltDeg: 52 })), "hold_still");
  assert.equal(firstHint(good({ ovalTiltDeg: null, round: false })), null); // a spoon's rim is an oval anyway
});

test("a small katori the phone cannot focus on any closer is taken smaller on the screen", () => {
  assert.equal(firstHint(good({ ...rimAt({ a: 110, b: 66 }), surfaceCm: 14 })), null);
  assert.equal(firstHint(good({ ...rimAt({ a: 110, b: 66 }), surfaceCm: 25 })), "closer");
});

test("the picture takes itself once, only after half a second of everything right", () => {
  const guide = new CaptureGuide();
  const seen = [];
  for (let t = 0; t <= 400; t += 50) seen.push(guide.see(good({ timeMs: t })));
  assert.ok(seen.every((view) => !view.takePicture && !view.green), "not before half a second");
  guide.see(good({ timeMs: 450, tiltDeg: 50 })); // one bad moment starts the wait again
  for (let t = 500; t <= 950; t += 50) assert.equal(guide.see(good({ timeMs: t })).takePicture, false);
  const taken = guide.see(good({ timeMs: 1000 }));
  assert.deepEqual([taken.takePicture, taken.green, taken.keepFrame, taken.hint], [true, true, true, "move_back"]);
  assert.equal(guide.see(good({ timeMs: 1050 })).takePicture, false);
});

test("a shaking hand never gets a picture, only 'hold still'", () => {
  const guide = new CaptureGuide();
  let last = null;
  for (let t = 0; t <= 3000; t += 50) {
    last = guide.see(good({ timeMs: t, position: [t % 100 ? 1 : 0, 0, 0] }));
    assert.equal(last.takePicture, false);
  }
  assert.equal(last.hint, "hold_still");
});

function afterThePicture() {
  const guide = new CaptureGuide();
  for (let t = 0; t <= 500; t += 50) guide.see(good({ timeMs: t }));
  assert.equal(guide.phase, "move_back");
  return guide;
}
const backBy = (cm, timeMs) => good({ timeMs, position: [0, 0, cm], ...rimAt({ a: (200 * 22) / (22 + cm), b: 100 }) });

test("moving back ends by itself after 10 cm, and stopping early asks for a little more", () => {
  const guide = afterThePicture();
  for (let t = 550, cm = 0; cm < 9.5; t += 100, cm += 0.5) assert.equal(guide.see(backBy(cm, t)).phase, "move_back");
  assert.equal(guide.see(backBy(10, 2600)).phase, "done");
  const stopped = afterThePicture();
  stopped.see(backBy(3, 900));
  assert.equal(stopped.see(backBy(3.2, 1500)).hint, "move_back");
  assert.equal(stopped.see(backBy(3.2, 2600)).hint, "move_back_more");
});

test("a short loss of the rim is waited out, a long one starts again with a new picture", () => {
  const guide = afterThePicture();
  assert.equal(guide.see(good({ timeMs: 900, rim: null })).keepFrame, false);
  assert.equal(guide.phase, "move_back");
  const lost = guide.see(good({ timeMs: 2600, rim: null }));
  assert.deepEqual([lost.phase, lost.startedAgain], ["fit", true]);
});

// ---- the result ----

const someShape = { low: 0.23, high: 0.28, depthLow: 0.36, depthHigh: 0.44, wall: "straight", foot: false };
const someSize = { halfWidthCm: 5, travelCm: 12, scatter: 0.005 };

test("the result is a range with its source, and holds nothing else: no middle, no picture, no position", () => {
  const result = captureResult("katori", someSize, someShape);
  assert.deepEqual(Object.keys(result).sort(), [
    "depth_cm", "foot", "high", "low", "measure", "shape", "shape_error", "source", "state", "utensil", "wall", "width_cm",
  ]);
  assert.deepEqual([result.state, result.measure, result.source], ["approximate", "ml", "ar_capture"]);
  for (const range of [result, result.width_cm, result.depth_cm]) assert.ok(range.low > 0 && range.low < range.high);
  assert.ok(JSON.stringify(result).length < 400);
});

test("every error is taken at its worst at once, and the low end allows for a thick wall", () => {
  const { low, high } = captureResult("katori", someSize, someShape);
  assert.ok(high >= 0.28 * (10 * 1.06) ** 3, "high end");
  assert.ok(low <= 0.23 * (10 * 0.94) ** 3 * 0.93, "low end, inside the steel");
  const thick = captureResult("cup", someSize, someShape);
  assert.ok(thick.low < low && thick.high === high);
});

test("no shape, no size: the state is unknown and says why", () => {
  assert.deepEqual(captureResult("katori", someSize, { problem: "wall_hidden" }), { state: "unknown", utensil: "katori", problem: "wall_hidden" });
  assert.throws(() => captureResult("bucket", someSize, someShape));
});

test("the AR code can send nothing: no network call and no storage in any of its files", () => {
  const folder = new URL("../../web/setup/ar/", import.meta.url);
  const files = readdirSync(folder).filter((name) => name.endsWith(".js"));
  assert.ok(files.length >= 9);
  for (const name of files) {
    const code = readFileSync(new URL(name, folder), "utf8");
    assert.ok(!/\bfetch\(|XMLHttpRequest|sendBeacon|WebSocket|localStorage|indexedDB|toDataURL|toBlob/.test(code), name);
  }
});

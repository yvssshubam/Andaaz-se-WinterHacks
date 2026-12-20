// Shape from the picture (measuring doc, "Shape from the picture"): depth over width, the wall's
// curve and a foot ring, from the outline below the rim. No centimetres here: volume is
// shape number * width^3, and the shape number needs only the picture.
//
// A shape is [depth, base, wall, foot, footWidth, lean, tipLong, tipShort], in half rim widths:
//   depth      from the rim down to the counter
//   base       half width of the flat bottom
//   wall       1 straight, above 1 rounded, below 1 flaring at the rim
//   foot       share of the depth that is a ring under the bowl (0 for none)
//   footWidth  half width of that ring
//   lean       0 curves all the way up, towards 1 the wall also leans out at the rim
//   tips       how far AR's "straight up" is off, in radians: one degree moves the foot of a tall
//              glass by several pixels, so it is fitted too and never read as shape
//
// Several shapes draw nearly the same outline, so the answer is never the best one alone: it is
// the range of shape numbers over every shape that fits the picture about as well.

import { distanceMeter, turnOf } from "./ellipse.js";
import { project } from "./camera.js";
import { cross, dot, length, repeatableRandom, subtract, times, unit } from "./linear.js";

const HEIGHTS = 26;
const FURTHEST_PX = 0.04; // of the rim's half width: a point further off than this is "missing"
const FURTHEST_AT_FIRST = 0.16; // while searching: must reach over one step of the first grid
const LEAST_SEEN = 0.6; // share of the drawn outline that must have an edge on it
const LEAST_OUTLINE = 0.8; // half rim widths of wall and base line that must show
const WORST_FIT = 0.012; // half rim widths: a worse best fit is not this kind of utensil
const LEAST_EXPLAINED = 0.9; // of the edge length the best shape accounts for
// The design expects the depth from a 30 to 45 degree picture to be off by about 0.2 cm in
// 4 cm. No shape is ever surer than that.
export const SHAPE_ERROR = 0.05;
const DIRECTIONS = [ // one thing at a time, and pairs that hide each other's effect
  [1, 0, 0, 0, 0, 0, 0, 0], [0, 1, 0, 0, 0, 0, 0, 0], [0, 0, 1, 0, 0, 0, 0, 0], [0, 0, 0, 1, 0, 0, 0, 0],
  [0, 0, 0, 0, 1, 0, 0, 0], [0, 0, 0, 0, 0, 1, 0, 0], [1, 1, 0, 0, 0, 0, 0, 0], [1, -1, 0, 0, 0, 0, 0, 0],
  [0, 1, 1, 0, 0, 0, 0, 0], [0, 1, -1, 0, 0, 0, 0, 0], [1, 0, 1, 0, 0, 0, 0, 0], [1, 0, -1, 0, 0, 0, 0, 0],
  [1, 1, 1, 0, 0, 0, 0, 0], [1, 1, -1, 0, 0, 0, 0, 0], [1, -1, 1, 0, 0, 0, 0, 0], [1, -1, -1, 0, 0, 0, 0, 0],
  [1, 0, 0, 1, 0, 0, 0, 0], [0, 1, 0, 1, 0, 0, 0, 0], [0, 1, 0, 0, 0, 1, 0, 0], [0, 1, 0, 0, 0, -1, 0, 0],
  [0, 0, 1, 0, 0, 1, 0, 0], [0, 0, 1, 0, 0, -1, 0, 0], [1, 0, 0, 0, 0, 1, 0, 0], [1, 0, 0, 0, 0, -1, 0, 0],
  [0, 0, 0, 0, 0, 0, 1, 0], [0, 0, 0, 0, 0, 0, 0, 1], [1, 0, 0, 0, 0, 0, 1, 0], [1, 0, 0, 0, 0, 0, -1, 0],
  [1, 0, 0, 0, 0, 0, 0, 1], [1, 0, 0, 0, 0, 0, 0, -1],
];
const STEPS = [0.08, 0.08, 0.5, 0.04, 0.08, 0.12, 0.006, 0.006];
const MOST_TIP = 0.02; // about 1.1 degrees. ASSUMPTION: the phone test shows the oval's angle beside AR's
const STARTS = 12;
const SHAKEN = 3;
const JUMPS = 120;
const FEET = [[0, 0.5], [0.1, 0.45], [0.2, 0.45], [0.15, 0.65]]; // share of the depth, half width

// pose: from rimPose. kind: a row of UTENSILS. Returns { low, high, depthLow, depthHigh, wall,
// foot } or { problem }: "wall_hidden" (try a lower angle) or "outline_not_clear".
export function shapeFromOutline(chains, { lens, ellipse, pose, kind }) {
  const below = edgesBelowTheRim(chains, ellipse, kind);
  const edges = new EdgeMap(below, FURTHEST_PX * ellipse.a);
  const roughEdges = new EdgeMap(below.filter((_, i) => i % 3 === 0), FURTHEST_AT_FIRST * ellipse.a);
  if (edges.count < 25) return { problem: "wall_hidden" };
  const limits = limitsOf(kind);

  const tried = [];
  const missOf = (shape) => {
    const result = outlineMiss(shape, pose, lens, ellipse, edges, kind);
    tried.push({ shape, ...result });
    return result;
  };
  const roughMissOf = (shape) => outlineMiss(shape, pose, lens, ellipse, roughEdges, kind);
  const slack = Math.max(0.8, 0.006 * ellipse.a); // about a pixel
  const best = search(limits, kind, roughMissOf, missOf, slack);
  // Seen from too high, a wide shallow bowl hides its wall behind its own rim. A lower angle helps.
  if (!best || best.explained < LEAST_OUTLINE * ellipse.a) return { problem: "wall_hidden" };
  if (best.seen < LEAST_SEEN) return { problem: "outline_not_clear" };
  if (best.square > Math.max(2, WORST_FIT * ellipse.a) ** 2) return { problem: "outline_not_clear" };

  // Every shape within about a pixel of the best one could be the real one
  const allowed = best.square + slack * slack;
  const fits = (item) => item.square <= allowed && item.explained >= LEAST_EXPLAINED * best.explained;
  const fitting = tried.filter(fits).map((item) => item.shape);
  const roundness = kind.round ? 1 : pose.roundness;
  const numberOf = (shape) => shapeNumber(shape, roundness);
  const reach = (measure, side) => side * furthest(fitting, limits, (shape) => fits(missOf(shape)), (shape) => side * measure(shape));
  const error = SHAPE_ERROR + kind.extraShapeError;
  const bowlDepth = (shape) => (shape[0] * (1 - shape[3])) / 2;
  return {
    low: reach(numberOf, -1) * (1 - error),
    high: reach(numberOf, 1) * (1 + error),
    depthLow: reach(bowlDepth, -1) * (1 - error),
    depthHigh: reach(bowlDepth, 1) * (1 + error),
    wall: wallName(best.shape),
    foot: best.shape[3] > 0.02,
    missPx: Math.sqrt(best.square),
  };
}

function wallName([, base, wall, , , lean]) {
  const bulge = halfWidthAt(0.5, base, wall, lean) - (1 + base) / 2; // against a straight wall
  return bulge > 0.05 ? "rounded" : bulge < -0.04 ? "flared" : "straight";
}

// Volume = shape number * width^3 (width: the full rim width). The foot holds no food.
export function shapeNumber([depth, base, wall, foot, , lean = 0], roundness = 1) {
  const steps = 200;
  let squares = 0;
  for (let i = 0; i < steps; i++) squares += halfWidthAt((i + 0.5) / steps, base, wall, lean) ** 2;
  return ((Math.PI / 4) * roundness * (depth / 2) * (1 - foot) * squares) / steps;
}

// Half width of the bowl at a share of its height: 0 is the bottom, 1 the rim.
export function halfWidthAt(height, base, wall, lean = 0) {
  const curved = (1 - (1 - height) ** wall) ** (1 / wall);
  return base + (1 - base) * (lean * height + (1 - lean) * curved);
}

function widening(height, base, wall, lean) {
  const left = 1 - height;
  const curved = Math.max(1e-9, 1 - left ** wall) ** (1 / wall - 1) * Math.max(1e-9, left) ** (wall - 1);
  return (1 - base) * (lean + (1 - lean) * curved);
}

// Her phone as the katori sees it: how far to the side and how high above the rim. An oval rim is
// squeezed into a circle first (and stretched back when drawn), so one formula does both.
export function sideView(pose, round = true, tipLong = 0, tipShort = 0) {
  const up = unit(pose.normal.map((value, i) => value + tipLong * pose.longSide[i] + tipShort * pose.shortSide[i]));
  const longSide = unit(subtract(pose.longSide, times(up, dot(up, pose.longSide))));
  const shortSide = cross(up, longSide);
  const squeeze = round ? 1 : pose.roundness;
  const phone = times(pose.centre, -1);
  const above = dot(phone, up);
  const sideways = [dot(phone, longSide), dot(phone, shortSide) / squeeze];
  const aside = length(sideways);
  const [c, s] = times(sideways, 1 / aside);
  const toPlace = (x, y, z) => {
    const alongLong = c * x - s * y;
    const alongShort = (s * x + c * y) * squeeze;
    return pose.centre.map((value, i) => value + alongLong * longSide[i] + alongShort * shortSide[i] + z * up[i]);
  };
  return { above, aside, toPlace };
}

// The outline of the bowl below its rim, in the picture. At each height the wall is on the
// outline where it is seen exactly edge-on; where the bottom shows, its front edge closes it.
export function outlineOf([depth, base, wall, foot, footWidth, lean = 0], view, lens) {
  const places = [];
  const addPart = (onFoot, bottom, height, baseWidth, widthAt, wideningAt) => {
    const put = (x, y, z) => {
      const point = project(lens, view.toPlace(x, y, z - depth));
      if (point) places.push({ point, onFoot });
    };
    const phoneHeight = view.above + depth;
    let baseTurn = null;
    for (let i = 0; i <= HEIGHTS; i++) {
      const share = Math.min(0.999, Math.max(1e-4, (i / HEIGHTS) ** 1.7));
      const z = bottom + share * height;
      const halfWidth = widthAt(share);
      const cosine = (halfWidth + (wideningAt(share) / height) * (phoneHeight - z)) / view.aside;
      if (Math.abs(cosine) > 1) continue;
      const turn = Math.acos(cosine);
      if (baseTurn === null) baseTurn = i === 0 ? turn : 0;
      for (const side of [1, -1]) {
        put(halfWidth * Math.cos(turn), side * halfWidth * Math.sin(turn), z);
      }
    }
    const steps = 24;
    for (let i = 0; baseTurn && i <= steps; i++) {
      const turn = baseTurn * ((2 * i) / steps - 1);
      put(baseWidth * Math.cos(turn), baseWidth * Math.sin(turn), bottom);
    }
  };
  addPart(false, foot * depth, (1 - foot) * depth, base, (s) => halfWidthAt(s, base, wall, lean), (s) => widening(s, base, wall, lean));
  if (foot > 0) addPart(true, 0, foot * depth, footWidth, () => footWidth, () => 0);
  return places;
}

// Edges that can be the outline: outside the rim's oval and not on it (a rolled steel lip draws
// a second line just under the rim).
function edgesBelowTheRim(chains, ellipse, kind) {
  const distance = distanceMeter(ellipse);
  const gap = rimGap(ellipse, kind);
  return chains.flat().filter((point) => distance(point) > gap);
}

const rimGap = (ellipse, kind) => (kind.depth[0] < 0.1 ? 0.03 : 0.06) * ellipse.a;

// How badly a shape's outline fits the edges, measured at even steps along it:
//   square     mean squared distance to the nearest edge. A missing piece (glare, a handle) costs a
//              fixed amount, so it cannot pull the shape towards it
//   seen       share of the drawn outline with an edge on it
//   explained  length of real edge it accounts for, so half a glass does not pass for a whole one
function outlineMiss(shape, pose, lens, ellipse, edges, kind) {
  const none = { square: Infinity, seen: 0, explained: 0 };
  const distance = distanceMeter(ellipse);
  const gap = rimGap(ellipse, kind);
  const visible = outermostOnly(outlineOf(shape, sideView(pose, kind.round, shape[6], shape[7]), lens), ellipse);
  const step = ellipse.a / 25;
  const samples = evenly(visible, step).filter((sample) => distance(sample.point) > gap);
  if (samples.length < 12) return none;
  // A ring that does not show in the outline is a guess, not a reading
  if (shape[3] > 0 && samples.filter((sample) => sample.onFoot).length < 0.12 * samples.length) return none;
  let square = 0;
  let seen = 0;
  for (const { point } of samples) {
    const miss = edges.nearest(point);
    square += miss * miss;
    if (miss < edges.furthest) seen += 1;
  }
  return { square: square / samples.length, seen: seen / samples.length, explained: seen * step };
}

// A bowl that bulges hides part of its own foot: only the outer line is visible. In order, from
// one side of the rim round the front to the other.
function outermostOnly(places, ellipse) {
  const sectors = new Map();
  for (const place of places) {
    const turn = turnOf(ellipse, place.point);
    const sector = Math.round(((turn < -Math.PI / 2 ? turn + 2 * Math.PI : turn) * 60) / Math.PI);
    const away = Math.hypot(place.point[0] - ellipse.cx, place.point[1] - ellipse.cy);
    if (!(sectors.get(sector)?.away >= away)) sectors.set(sector, { ...place, away, sector });
  }
  return [...sectors.values()].sort((one, other) => one.sector - other.sector);
}

function evenly(line, step) {
  const samples = [];
  for (let i = 0; i + 1 < line.length; i++) {
    const [x1, y1] = line[i].point;
    const [x2, y2] = line[i + 1].point;
    const count = Math.max(1, Math.round(Math.hypot(x2 - x1, y2 - y1) / step));
    for (let k = 0; k < count; k++) {
      samples.push({ point: [x1 + ((x2 - x1) * k) / count, y1 + ((y2 - y1) * k) / count], onFoot: line[i].onFoot && line[i + 1].onFoot });
    }
  }
  return samples;
}

function limitsOf(kind) {
  return {
    low: [2 * kind.depth[0], kind.base[0], kind.wall[0], 0, 0.15, 0, -MOST_TIP, -MOST_TIP],
    high: [2 * kind.depth[1], kind.base[1], kind.wall[1], kind.foot ? 0.35 : 0, 1, 0.9, MOST_TIP, MOST_TIP],
  };
}

// A foot is a step in the outline, so it is clearly narrower than the bowl just above it.
// Without this, any straight wall could be read as a bowl on a ring of its own width.
function allowedShape(shape, { low, high }) {
  if (shape.some((value, i) => value < low[i] - 1e-9 || value > high[i] + 1e-9)) return false;
  return shape[3] === 0 || (shape[3] >= 0.04 && shape[4] <= 0.9 * halfWidthAt(0.1, shape[1], shape[2], shape[5]));
}

// First roughly, with edges that pull from far away, then exactly. Of shapes that fit about equally
// well, the one that accounts for the most edge: a short glass also fits the top of a tall one.
function search(limits, kind, roughMissOf, missOf, slack) {
  const starts = [];
  const between = (i, share) => limits.low[i] + share * (limits.high[i] - limits.low[i]);
  for (let d = 0; d <= 16; d++) {
    for (let b = 0; b <= 5; b++) {
      for (const [wall, lean] of [[0.7, 0], [1, 0], [1.5, 0], [2, 0], [3, 0], [5, 0], [2, 0.5], [4, 0.5]]) {
        for (const [foot, footWidth] of kind.foot ? FEET : [[0, 0.5]]) {
          const shape = [between(0, (d / 16) ** 1.5), between(1, b / 5), Math.min(limits.high[2], Math.max(limits.low[2], wall)), foot, footWidth, lean, 0, 0];
          if (allowedShape(shape, limits)) starts.push({ shape, ...roughMissOf(shape) });
        }
      }
    }
  }
  starts.sort((a, b) => a.square - b.square);
  const chosen = []; // the best starts that are not all the same shape
  for (const start of starts) {
    if (chosen.length === STARTS || !(start.square < Infinity)) break;
    if (!chosen.some((other) => alike(other.shape, start.shape))) chosen.push(start);
  }
  const finished = chosen.map((start) => {
    const { shape } = settle(start, limits, roughMissOf, 0.2);
    return settle({ shape, ...missOf(shape) }, limits, missOf);
  }).filter((item) => item.square < Infinity);
  if (!finished.length) return null;
  finished.sort((a, b) => a.square - b.square);
  for (let i = 0; i < Math.min(SHAKEN, finished.length); i++) finished[i] = shakeLoose(finished[i], limits, missOf);
  const closest = Math.min(...finished.map((item) => item.square));
  return finished.filter((item) => item.square <= closest + slack * slack)
    .reduce((a, b) => (b.explained > 1.05 * a.explained || (b.explained > 0.95 * a.explained && b.square < a.square) ? b : a));
}

// Depth, curve and tip can hide each other's effect all at once, and then no single step helps. A
// few jumps in every direction together get out of that. The same jumps every time.
function shakeLoose(start, limits, missOf) {
  const random = repeatableRandom(17);
  let best = start;
  for (let jump = 0; jump < JUMPS; jump++) {
    const size = 2 * (1 - jump / JUMPS) + 0.2;
    const shape = kept(best.shape.map((value, i) => value + size * STEPS[i] * (2 * random() - 1)), best.shape[3] > 0, limits);
    if (!allowedShape(shape, limits)) continue;
    const landed = { shape, ...missOf(shape) };
    if (landed.square < 1.5 * best.square) {
      const settled = settle(landed, limits, missOf, 0.2);
      if (settled.square < best.square) best = settled;
    }
  }
  return settle(best, limits, missOf);
}

const alike = (one, other) => Math.abs(one[0] - other[0]) < 0.12 && Math.abs(one[1] - other[1]) < 0.25 && (one[3] > 0) === (other[3] > 0);

function settle(start, limits, missOf, smallest = 0.02) {
  let best = start;
  for (let size = 1; size > smallest; ) {
    const better = neighbours(best.shape, size, limits).map((shape) => ({ shape, ...missOf(shape) }))
      .reduce((a, b) => (b.square < a.square ? b : a), best);
    if (better === best) size /= 2;
    else best = better;
  }
  return best;
}

// The furthest value over the shapes that fit: walks on from the furthest few found so far.
function furthest(fitting, limits, stillFits, measure) {
  const ranked = fitting.map((shape) => ({ shape, value: measure(shape) })).sort((a, b) => b.value - a.value);
  const from = [0, 0.1, 0.4].map((share) => ranked[Math.floor(share * (ranked.length - 1))]);
  return Math.max(...from.map(({ shape }) => push(shape, limits, stillFits, measure)));
}

// Walks in one direction (a bigger or a smaller value) while the outline still fits.
function push(start, limits, stillFits, measure) {
  let best = { shape: start, value: measure(start) };
  for (let size = 1; size > 0.02; ) {
    let next = best;
    for (const shape of neighbours(best.shape, size, limits)) {
      const value = measure(shape);
      if (value > next.value + 1e-6 && stillFits(shape)) next = { shape, value };
    }
    if (next === best) size /= 2;
    else best = next;
  }
  return best.value;
}

function neighbours(shape, size, limits) {
  const found = [];
  for (const direction of DIRECTIONS) {
    for (const side of [1, -1]) {
      const next = kept(shape.map((value, i) => value + side * size * direction[i] * STEPS[i]), direction[3] * side > 0, limits);
      if (allowedShape(next, limits)) found.push(next);
    }
  }
  return found;
}

// Back inside the limits. A foot is either really there (4 percent of the depth) or not at all.
function kept(shape, withFoot, limits) {
  const next = shape.map((value, i) => Math.min(limits.high[i], Math.max(limits.low[i], value)));
  if (next[3] < 0.04) next[3] = withFoot && limits.high[3] > 0 ? 0.04 : 0;
  return next;
}

// Finds the nearest edge point quickly, looking only as far as "furthest".
class EdgeMap {
  constructor(points, furthest) {
    this.furthest = furthest;
    this.count = points.length;
    this.cells = new Map();
    for (const point of points) {
      const key = this.#key(Math.floor(point[0] / furthest), Math.floor(point[1] / furthest));
      if (!this.cells.has(key)) this.cells.set(key, []);
      this.cells.get(key).push(point);
    }
  }

  #key(column, row) {
    return column * 100003 + row;
  }

  nearest([x, y]) {
    const column = Math.floor(x / this.furthest);
    const row = Math.floor(y / this.furthest);
    let best = this.furthest * this.furthest;
    for (let i = column - 1; i <= column + 1; i++) {
      for (let j = row - 1; j <= row + 1; j++) {
        for (const point of this.cells.get(this.#key(i, j)) ?? []) {
          best = Math.min(best, (point[0] - x) ** 2 + (point[1] - y) ** 2);
        }
      }
    }
    return Math.sqrt(best);
  }
}

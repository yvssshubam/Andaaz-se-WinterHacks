// Finds the rim among the edges of one camera picture.
//
// Input is edge chains: lists of [x, y] points that OpenCV.js finds in the picture. Steel gives
// many false edges (glare, reflections, the inside bottom, shadows), so three points at a time
// are tried as a level circle, and the circle that the most of its own line supports wins.

import { boxAround, distanceMeter, fitEllipse, turnOf } from "./ellipse.js";
import { levelAxes, levelRim, onLevelPlane, rayThrough, roundRimPose } from "./camera.js";
import { repeatableRandom, solve } from "./linear.js";

const TRIES = 700;
const TRIES_WHEN_FOLLOWING = 120; // near the last rim most points are rim already
const MOST_POINTS = 1500; // enough for a steady fit, few enough for every frame
const MOST_WHEN_FOLLOWING = 700;
const SECTORS = 72;
export const LEAST_SUPPORTED = 0.5; // half of the oval must really be seen
const ENCLOSING_SUPPORTED = 0.6;
const ROUND_ENOUGH = 0.9; // a "round" rim flatter than this from above is something else

// options: { lens, up, round: true for katori, glass, cup, karchi and plate, false for a spoon,
//            near: the rim in the frame before, if any }
export function findRim(chains, { lens, up, round = true, near = null }) {
  const tolerance = Math.max(1, lens.width / 600);
  const all = chains.flatMap((chain, id) => chain.map((point) => ({ point, id })));
  const pool = near ? thinOut(closeTo(near, all), MOST_WHEN_FOLLOWING) : thinOut(all, MOST_POINTS);
  const tries = near ? TRIES_WHEN_FOLLOWING : TRIES;
  if (pool.length < 30) return near ? findRim(chains, { lens, up, round }) : null;

  const candidates = round ? levelCircles(pool, lens, up, tolerance, tries) : ovals(pool, lens, up, tolerance, tries);
  const fits = candidates
    .map((ellipse) => refine(ellipse, pool, tolerance))
    .filter((rim) => rim && rim.supported >= LEAST_SUPPORTED && looksLikeARim(rim, lens, up, round));
  if (!fits.length) return near ? findRim(chains, { lens, up, round }) : null;

  const best = fits.reduce((a, b) => (worth(b, lens) > worth(a, lens) ? b : a));
  const rim = outermost(best, fits);
  const box = boxAround(rim.ellipse);
  return {
    ...rim,
    cutOff: box.left < 2 || box.top < 2 || box.right > lens.width - 2 || box.bottom > lens.height - 2,
  };
}

// Where the rim is from the camera, in half rim widths, for moveback.js and shape.js.
export function rimPose(lens, ellipse, up, round = true) {
  const level = levelRim(lens, ellipse, up);
  if (!level || !round) return level;
  const pose = roundRimPose(lens, ellipse, up);
  return pose && { ...level, centre: pose.centre, roundness: level.roundness, ovalTiltDeg: pose.tiltDeg };
}

function thinOut(points, most) {
  if (points.length <= most) return points;
  const step = points.length / most;
  return Array.from({ length: most }, (_, i) => points[Math.floor(i * step)]);
}

function closeTo(ellipse, points) {
  const distance = distanceMeter(ellipse);
  return points.filter(({ point }) => Math.abs(distance(point)) < 0.12 * ellipse.a);
}

// A level circle has only three unknowns once gravity is known, so three points are enough.
function levelCircles(pool, lens, up, tolerance, tries) {
  const { across, along } = levelAxes(up);
  const flat = pool.map(({ point, id }) => ({ id, point, plan: onLevelPlane(rayThrough(lens, point), up, across, along) }))
    .filter((p) => p.plan);
  const pick = picker(flat);
  const kept = new Shortlist();
  for (let attempt = 0; attempt < tries; attempt++) {
    const three = pick(3, attempt);
    const circle = three && circleThrough(three.map((p) => p.plan));
    if (!circle) continue;
    const outline = [];
    for (let k = 0; k < 12; k++) {
      const x = circle.x + circle.radius * Math.cos((k / 6) * Math.PI);
      const y = circle.y + circle.radius * Math.sin((k / 6) * Math.PI);
      const seen = [0, 1, 2].map((i) => x * across[i] + y * along[i] - up[i]);
      if (seen[2] < -1e-6) outline.push([lens.cx + (lens.fx * seen[0]) / -seen[2], lens.cy - (lens.fy * seen[1]) / -seen[2]]);
    }
    const ellipse = outline.length === 12 && fitEllipse(outline);
    if (ellipse && possible(ellipse, lens)) kept.offer(ellipse, supportOf(ellipse, flat, tolerance));
  }
  return kept.best();
}

// A spoon's rim is an oval from above too, so it takes points along one chain.
function ovals(pool, lens, up, tolerance, tries) {
  const pick = picker(pool);
  const kept = new Shortlist();
  for (let attempt = 0; attempt < tries; attempt++) {
    const some = pick(8, 0);
    const ellipse = some && fitEllipse(some.map((p) => p.point));
    if (ellipse && possible(ellipse, lens)) kept.offer(ellipse, supportOf(ellipse, pool, tolerance));
  }
  return kept.best();
}

// Even attempts take all points from one chain (they more likely share an oval); odd ones from
// anywhere, because glare breaks a rim into several chains.
function picker(points) {
  const random = repeatableRandom(points.length);
  const chains = new Map();
  for (const point of points) chains.set(point.id, [...(chains.get(point.id) ?? []), point]);
  return (count, attempt) => {
    const first = points[Math.floor(random() * points.length)];
    const from = attempt % 2 ? points : chains.get(first.id);
    if (from.length < count * 3) return null;
    const start = random();
    const span = attempt % 2 ? 1 : 0.3 + 0.7 * random();
    return Array.from({ length: count }, (_, k) =>
      from[Math.floor((attempt % 2 ? random() : (start + (span * (k + random() * 0.5)) / count) % 1) * from.length)]);
  };
}

class Shortlist {
  #found = [];

  offer(ellipse, support) {
    const twin = this.#found.findIndex((other) => sameOval(other.ellipse, ellipse));
    if (twin >= 0) {
      if (support > this.#found[twin].support) this.#found[twin] = { ellipse, support };
      return;
    }
    this.#found.push({ ellipse, support });
    this.#found.sort((a, b) => b.support - a.support);
    this.#found.length = Math.min(this.#found.length, 10);
  }

  best() {
    return this.#found.map((item) => item.ellipse);
  }
}

const sameOval = (one, other) =>
  Math.hypot(one.cx - other.cx, one.cy - other.cy) < 0.02 * one.a && Math.abs(one.a / other.a - 1) < 0.02;

function circleThrough(points) {
  const found = solve(points.map(([x, y]) => [x, y, 1]), points.map(([x, y]) => -(x * x + y * y)));
  if (!found) return null;
  const [x, y] = [-found[0] / 2, -found[1] / 2];
  const square = x * x + y * y - found[2];
  return square > 0 ? { x, y, radius: Math.sqrt(square) } : null;
}

function possible(ellipse, lens) {
  const smallest = 0.04 * lens.width;
  return ellipse.a > smallest && ellipse.a < lens.width && ellipse.b > 0.15 * ellipse.a &&
    ellipse.cx > 0 && ellipse.cx < lens.width && ellipse.cy > 0 && ellipse.cy < lens.height;
}

// The share of the oval, all the way round, that has an edge on it.
function supportOf(ellipse, pool, tolerance) {
  const distance = distanceMeter(ellipse);
  const seen = new Set();
  for (const { point } of pool) {
    if (Math.abs(distance(point)) <= tolerance) {
      seen.add(Math.floor(((turnOf(ellipse, point) / (2 * Math.PI) + 1) % 1) * SECTORS));
    }
  }
  return seen.size / SECTORS;
}

// Steel has two edges at the rim, a few pixels apart. An oval between them belongs to neither, so
// the first rounds follow the outer one, sector by sector, and the last rounds only tidy up.
function refine(start, pool, tolerance) {
  let ellipse = start;
  let on = [];
  for (const { reach, outerOnly } of [
    { reach: 3, outerOnly: true }, { reach: 2.5, outerOnly: true }, { reach: 2, outerOnly: true },
    { reach: 1.5 }, { reach: 1.2 }, { reach: 1.2 },
  ]) {
    const distance = distanceMeter(ellipse);
    on = pool.filter(({ point }) => Math.abs(distance(point)) <= reach * tolerance);
    if (outerOnly) on = outerEdge(on, ellipse, distance, tolerance);
    const next = fitEllipse(on.map((p) => p.point));
    if (!next) return null;
    ellipse = next;
  }
  const distance = distanceMeter(ellipse);
  const missPx = Math.sqrt(on.reduce((sum, { point }) => sum + distance(point) ** 2, 0) / on.length);
  return { ellipse, supported: supportOf(ellipse, pool, tolerance), missPx };
}

function outerEdge(on, ellipse, distance, tolerance) {
  const sectorOf = ({ point }) => Math.floor(((turnOf(ellipse, point) / (2 * Math.PI) + 1) % 1) * SECTORS);
  const furthest = new Map();
  for (const item of on) furthest.set(sectorOf(item), Math.max(furthest.get(sectorOf(item)) ?? -Infinity, distance(item.point)));
  return on.filter((item) => distance(item.point) > furthest.get(sectorOf(item)) - 1.2 * tolerance);
}

function looksLikeARim({ ellipse }, lens, up, round) {
  if (!possible(ellipse, lens)) return false;
  const level = levelRim(lens, ellipse, up);
  return Boolean(level) && (!round || level.roundness >= ROUND_ENOUGH);
}

// With two katoris in view, the one nearest the middle of the screen.
function worth({ ellipse, supported }, lens) {
  const off = Math.hypot(ellipse.cx - lens.cx, ellipse.cy - lens.cy) / lens.width;
  return supported * (1 - Math.min(0.6, off));
}

// The inside bottom and the inner edge of the steel are ovals too, inside the real rim. When a
// well supported oval goes round the best one, that is the rim. One of nearly the same size must be
// as well supported as the best: else it is a mix of the rim and the wall just under it.
function outermost(best, fits) {
  return fits
    .filter((rim) => rim.supported >= (rim.ellipse.a > 1.05 * best.ellipse.a ? ENCLOSING_SUPPORTED : 0.9 * best.supported) &&
      goesRound(rim.ellipse, best.ellipse))
    .reduce((widest, rim) => (rim.ellipse.a > widest.ellipse.a ? rim : widest), best);
}

function goesRound(outer, inner) {
  const distance = distanceMeter(outer);
  return outer.a >= inner.a && distance([inner.cx, inner.cy]) < 0 &&
    [0, 1, 2, 3].every((quarter) => {
      const turn = (quarter * Math.PI) / 2;
      const c = Math.cos(inner.angle);
      const s = Math.sin(inner.angle);
      const x = inner.a * Math.cos(turn);
      const y = inner.b * Math.sin(turn);
      return distance([inner.cx + x * c - y * s, inner.cy + x * s + y * c]) < 2;
    });
}

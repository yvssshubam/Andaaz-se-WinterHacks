// Fitting an oval to edge points. An ellipse is { cx, cy, a, b, angle }: the middle, half the
// long axis, half the short axis (all in the unit of the points) and the long axis's direction.

import { solve } from "./linear.js";

const FEWEST_POINTS = 6;
const REFINING_ROUNDS = 8;

// Least squares on the real distance from each point to the oval, to first order. The plain
// algebraic fit pulls a partly hidden rim too small; weighting by the slope corrects that.
export function fitEllipse(points) {
  if (points.length < FEWEST_POINTS) return null;
  const { middle, scale } = spreadOf(points);
  if (!(scale > 0)) return null;
  const near = points.map(([x, y]) => [(x - middle[0]) / scale, (y - middle[1]) / scale]);
  let weights = null;
  let conic = null;
  for (let round = 0; round < REFINING_ROUNDS; round++) {
    const next = algebraicFit(near, weights);
    if (!next || !ellipseOfConic(next)) return conic && backToPoints(conic, middle, scale);
    conic = next;
    weights = near.map(([x, y]) => {
      const [gx, gy] = slope(conic, x, y);
      return 1 / Math.max(gx * gx + gy * gy, 1e-9);
    });
  }
  return backToPoints(conic, middle, scale);
}

function spreadOf(points) {
  const middle = [0, 1].map((axis) => points.reduce((sum, p) => sum + p[axis], 0) / points.length);
  const scale = Math.sqrt(points.reduce((sum, p) => sum + (p[0] - middle[0]) ** 2 + (p[1] - middle[1]) ** 2, 0) / points.length);
  return { middle, scale };
}

// A x2 + B xy + C y2 + D x + E y + F = 0, with A + C = 1 (true of every ellipse up to its scale)
function algebraicFit(points, weights) {
  const normal = Array.from({ length: 5 }, () => new Array(5).fill(0));
  const right = new Array(5).fill(0);
  points.forEach(([x, y], index) => {
    const weight = weights ? weights[index] : 1;
    const row = [x * x - y * y, x * y, x, y, 1];
    const value = -y * y;
    for (let i = 0; i < 5; i++) {
      right[i] += weight * row[i] * value;
      for (let j = 0; j < 5; j++) normal[i][j] += weight * row[i] * row[j];
    }
  });
  const found = solve(normal, right);
  if (!found || found.some((value) => !Number.isFinite(value))) return null;
  const [A, B, D, E, F] = found;
  return [A, B, 1 - A, D, E, F];
}

const valueAt = ([A, B, C, D, E, F], x, y) => A * x * x + B * x * y + C * y * y + D * x + E * y + F;
const slope = ([A, B, C, D, E], x, y) => [2 * A * x + B * y + D, B * x + 2 * C * y + E];

function backToPoints(conic, middle, scale) {
  const e = ellipseOfConic(conic);
  return { cx: e.cx * scale + middle[0], cy: e.cy * scale + middle[1], a: e.a * scale, b: e.b * scale, angle: e.angle };
}

// Null when the curve is not an ellipse (a straight edge gives a parabola or hyperbola).
export function ellipseOfConic([A, B, C, D, E, F]) {
  const determinant = 4 * A * C - B * B;
  if (!(determinant > 1e-9)) return null;
  const cx = (B * E - 2 * C * D) / determinant;
  const cy = (B * D - 2 * A * E) / determinant;
  const atMiddle = valueAt([A, B, C, D, E, F], cx, cy);
  const half = Math.hypot(A - C, B) / 2;
  const small = (A + C) / 2 - half; // the long axis goes with the smaller curvature
  const large = (A + C) / 2 + half;
  if (!(-atMiddle / large > 0) || !(small > 0)) return null;
  const angle = half < 1e-12 ? 0 : Math.atan2(B, A - C) / 2 + Math.PI / 2;
  return { cx, cy, a: Math.sqrt(-atMiddle / small), b: Math.sqrt(-atMiddle / large), angle };
}

export function conicOf({ cx, cy, a, b, angle }) {
  const c = Math.cos(angle);
  const s = Math.sin(angle);
  const A = (c * c) / (a * a) + (s * s) / (b * b);
  const B = 2 * c * s * (1 / (a * a) - 1 / (b * b));
  const C = (s * s) / (a * a) + (c * c) / (b * b);
  return [A, B, C, -2 * A * cx - B * cy, -B * cx - 2 * C * cy, A * cx * cx + B * cx * cy + C * cy * cy - 1];
}

// How far a point is from the oval's line, to first order. Negative is inside.
export function distanceMeter(ellipse) {
  const conic = conicOf(ellipse);
  return ([x, y]) => {
    const [gx, gy] = slope(conic, x, y);
    const steepness = Math.hypot(gx, gy);
    return steepness < 1e-12 ? -ellipse.b : valueAt(conic, x, y) / steepness;
  };
}

export function pointOn({ cx, cy, a, b, angle }, turn) {
  const x = a * Math.cos(turn);
  const y = b * Math.sin(turn);
  return [cx + x * Math.cos(angle) - y * Math.sin(angle), cy + x * Math.sin(angle) + y * Math.cos(angle)];
}

// The turn at which a point sits around the oval: the opposite of pointOn.
export function turnOf({ cx, cy, a, b, angle }, [x, y]) {
  const dx = x - cx;
  const dy = y - cy;
  return Math.atan2((-dx * Math.sin(angle) + dy * Math.cos(angle)) / b, (dx * Math.cos(angle) + dy * Math.sin(angle)) / a);
}

export function boxAround({ cx, cy, a, b, angle }) {
  const halfWidth = Math.hypot(a * Math.cos(angle), b * Math.sin(angle));
  const halfHeight = Math.hypot(a * Math.sin(angle), b * Math.cos(angle));
  return { left: cx - halfWidth, right: cx + halfWidth, top: cy - halfHeight, bottom: cy + halfHeight };
}

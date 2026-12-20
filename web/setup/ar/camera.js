// The phone's camera as geometry: which pixel sees what, how the phone is tilted, and where a
// round rim is. Camera axes: x right, y up, z towards her (the camera looks along minus z).
// Picture axes: x right, y down, from the top left corner. World axes: y is straight up.

import { fitEllipse, conicOf, pointOn } from "./ellipse.js";
import { cross, dot, length, multiply, subtract, symmetricEigen, times, transpose, unit } from "./linear.js";

const DEGREES = 180 / Math.PI;
const inRange = (value) => Math.max(-1, Math.min(1, value));

// The focal length in pixels, from the projection matrix WebXR gives with each view
// (16 numbers, column by column), for a camera picture of this size.
export function lensFromProjection(projection, pictureWidth, pictureHeight) {
  return {
    fx: (pictureWidth / 2) * projection[0],
    fy: (pictureHeight / 2) * projection[5],
    cx: (pictureWidth / 2) * (1 - projection[8]),
    cy: (pictureHeight / 2) * (1 + projection[9]),
    width: pictureWidth,
    height: pictureHeight,
  };
}

export function project(lens, [x, y, z]) {
  if (!(z < 0)) return null; // behind the phone
  return [lens.cx + (lens.fx * x) / -z, lens.cy - (lens.fy * y) / -z];
}

export const rayThrough = (lens, [u, v]) => [(u - lens.cx) / lens.fx, -(v - lens.cy) / lens.fy, -1];

// Turns a camera direction into a world direction (orientation: the pose's quaternion).
export function toWorld({ x, y, z, w }, vector) {
  const axis = [x, y, z];
  const first = times(cross(axis, vector), 2);
  const second = cross(axis, first);
  return vector.map((value, i) => value + w * first[i] + second[i]);
}

export const toCamera = ({ x, y, z, w }, vector) => toWorld({ x: -x, y: -y, z: -z, w }, vector);
export const upInCamera = (orientation) => toCamera(orientation, [0, 1, 0]);

// The angle above the counter: 0 is level, 90 looks straight down.
// From the AR pose, from the motion sensor, and from a rim's own direction.
export const tiltOfPose = (orientation) => Math.asin(inRange(-toWorld(orientation, [0, 0, -1])[1])) * DEGREES;
export const tiltOfSensor = (beta, gamma) =>
  Math.asin(inRange(Math.cos(beta / DEGREES) * Math.cos(gamma / DEGREES))) * DEGREES;
const tiltOfNormal = (normal) => Math.asin(inRange(normal[2])) * DEGREES;

// Where a ROUND rim is, from its oval alone. The oval is the edge of a cone of sight lines, and
// only two planes cut that cone in a circle; gravity says which of the two it is.
// Lengths are in "half rim widths", because one picture cannot tell centimetres.
export function roundRimPose(lens, ellipse, up) {
  const [A, B, C, D, E, F] = conicOf(ellipse);
  const conic = [[A, B / 2, D / 2], [B / 2, C, E / 2], [D / 2, E / 2, F]];
  const toPicture = [[lens.fx, 0, -lens.cx], [0, -lens.fy, -lens.cy], [0, 0, -1]];
  const cone = multiply(transpose(toPicture), multiply(conic, toPicture));
  const { values: [l1, l2, l3], vectors } = symmetricEigen(cone);
  if (!(l2 > 0 && l3 < 0)) return null;
  const s = Math.sqrt(Math.max(0, (l1 - l2) / (l1 - l3)));
  const c = Math.sqrt((l2 - l3) / (l1 - l3));
  const g = (l1 - l3) / (2 * l2);
  // On the plane n.X = 1 the cone is also a sphere, so the cut is a circle.
  const fits = [s, -s].map((side) => {
    const normal = [side, 0, c];
    const sphere = [-g * side, 0, g * c];
    const along = 1 - dot(normal, sphere);
    const radius = Math.sqrt(Math.max(0, g * g - along * along));
    const inCamera = (v) => [0, 1, 2].map((i) => v[0] * vectors[0][i] + v[1] * vectors[1][i] + v[2] * vectors[2][i]);
    let centre = inCamera(sphere.map((value, i) => (value + along * normal[i]) / radius));
    let direction = inCamera(normal);
    if (centre[2] > 0) centre = times(centre, -1);
    if (dot(direction, up) < 0) direction = times(direction, -1);
    return { centre, normal: direction };
  });
  const best = dot(fits[0].normal, up) >= dot(fits[1].normal, up) ? fits[0] : fits[1];
  return { ...best, tiltDeg: tiltOfNormal(best.normal) };
}

// The rim seen from straight above, using gravity: how round it is, and for an oval rim (a
// spoon) where it is. Lengths are in half rim lengths.
export function levelRim(lens, ellipse, up) {
  const { across, along } = levelAxes(up);
  const flat = [];
  for (let step = 0; step < 24; step++) {
    const point = onLevelPlane(rayThrough(lens, pointOn(ellipse, (step / 24) * 2 * Math.PI)), up, across, along);
    if (!point) return null; // part of the oval is above the horizon: it is not a level rim
    flat.push(point);
  }
  const plan = fitEllipse(flat);
  if (!plan) return null;
  const inCamera = (x, y) => across.map((value, i) => x * value + y * along[i]);
  const centre = subtract(inCamera(plan.cx, plan.cy), up);
  const longSide = inCamera(Math.cos(plan.angle), Math.sin(plan.angle));
  return {
    centre: times(centre, 1 / plan.a),
    normal: up,
    roundness: plan.b / plan.a, // 1 is a perfect circle
    longSide,
    shortSide: cross(up, longSide),
  };
}

// Two level directions: across the picture, and away from her.
export function levelAxes(up) {
  const across = unit(cross([0, 0, -1], up));
  return { across, along: cross(up, across) };
}

// Where a sight line meets the level plane one unit below the camera.
export function onLevelPlane(ray, up, across, along) {
  const down = -dot(ray, up);
  if (!(down > 1e-3 * length(ray))) return null;
  return [dot(ray, across) / down, dot(ray, along) / down];
}

// Made-up katoris seen by a made-up phone, for the AR tests.
//
// This file works out its pictures its own way and imports nothing from web/setup/ar/. A vessel is
// a pile of flat discs, each painted into a picture through a full 4 x 4 projection matrix, and
// its outline is the edge of the paint. So a mistake in the measuring formulas cannot hide here.

const RAD = Math.PI / 180;

export function random(seed) {
  let a = seed >>> 0;
  const next = () => {
    a = (a + 0x9e3779b9) >>> 0;
    let t = a ^ (a >>> 16);
    t = Math.imul(t, 0x21f0aaad);
    t ^= t >>> 15;
    t = Math.imul(t, 0x735a2d97);
    return ((t ^ (t >>> 15)) >>> 0) / 4294967296;
  };
  const bell = () => Math.sqrt(-2 * Math.log(1 - next())) * Math.cos(2 * Math.PI * next());
  return { next, bell };
}

// ---- the phone ----

export const PICTURE = { width: 720, height: 1280 };

// A projection matrix like the one WebXR gives: 46 degrees wide, a little off the middle.
export function projectionMatrix({ width, height } = PICTURE, wideDeg = 46, offX = 0.01, offY = -0.015) {
  const near = 0.01;
  const far = 100;
  const p0 = 1 / Math.tan((wideDeg * RAD) / 2);
  return [p0, 0, 0, 0, 0, (p0 * width) / height, 0, 0, offX, offY, -(far + near) / (far - near), -1, 0, 0, (-2 * far * near) / (far - near), 0];
}

// Phone orientation as a quaternion: turned about the upright axis, tipped down, then rolled.
export function orientation(tiltDeg, turnDeg = 0, rollDeg = 0) {
  const about = (axis, degrees) => {
    const half = (degrees * RAD) / 2;
    return { x: axis[0] * Math.sin(half), y: axis[1] * Math.sin(half), z: axis[2] * Math.sin(half), w: Math.cos(half) };
  };
  return after(after(about([0, 1, 0], turnDeg), about([1, 0, 0], -tiltDeg)), about([0, 0, 1], rollDeg));
}

function after(a, b) {
  return {
    w: a.w * b.w - a.x * b.x - a.y * b.y - a.z * b.z,
    x: a.w * b.x + a.x * b.w + a.y * b.z - a.z * b.y,
    y: a.w * b.y - a.x * b.z + a.y * b.w + a.z * b.x,
    z: a.w * b.z + a.x * b.y - a.y * b.x + a.z * b.w,
  };
}

function matrixOf({ x, y, z, w }) {
  return [
    [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
    [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
    [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
  ];
}

// World centimetres to a picture point, by the book: world, camera, clip space, picture.
export function photographer(phone, projection = projectionMatrix(), { width, height } = PICTURE) {
  const turn = matrixOf(phone.orientation);
  return (point) => {
    const d = point.map((value, i) => value - phone.position[i]);
    const eye = [0, 1, 2].map((c) => turn[0][c] * d[0] + turn[1][c] * d[1] + turn[2][c] * d[2]);
    const clip = [0, 1, 3].map((r) => projection[r] * eye[0] + projection[r + 4] * eye[1] + projection[r + 8] * eye[2] + projection[r + 12]);
    return [((clip[0] / clip[2] + 1) / 2) * width, ((1 - clip[1] / clip[2]) / 2) * height];
  };
}

// A phone this far from a point, looking at it.
export function phoneAt(target, distanceCm, tiltDeg, turnDeg = 0, rollDeg = 0) {
  const q = orientation(tiltDeg, turnDeg, rollDeg);
  const turn = matrixOf(q);
  return { orientation: q, position: target.map((value, i) => value + turn[i][2] * distanceCm) };
}

// ---- the katoris: outside half width (cm) at each height (cm) above the counter ----

const straight = (bottom, top, height) => (z) => bottom + ((top - bottom) * z) / height;
const cap = (top, height) => {
  const ball = (top * top + height * height) / (2 * height);
  return (z) => Math.sqrt(Math.max(0, 2 * ball * z - z * z));
};
// A flat bottom, a round corner and a wall that leans out: how many steel katoris are pressed
const pressed = (bottom, top, height, corner) => (z) => {
  const wall = bottom + corner + ((top - bottom - corner) * z) / height;
  return z < corner ? wall - corner + Math.sqrt(corner * corner - (corner - z) ** 2) : wall;
};
const onFoot = (bowl, footHeight, footWidth) => (z) => (z < footHeight ? footWidth : bowl(z - footHeight));

// skin: wall thickness. solidBelow: height under the bowl that holds no food (a foot ring).
export const VESSELS = {
  "straight katori": { kind: "katori", height: 4, half: 5, skin: 0.08, at: straight(4, 5, 4) },
  "pressed steel katori": { kind: "katori", height: 3.6, half: 4.6, skin: 0.08, at: pressed(3.1, 4.6, 3.6, 0.9) },
  "round bowl": { kind: "katori", height: 4, half: 5, skin: 0.08, at: cap(5, 4) },
  "small deep katori": { kind: "katori", height: 3.5, half: 3.2, skin: 0.07, at: pressed(2.2, 3.2, 3.5, 0.7) },
  "wide flared bowl": { kind: "katori", height: 5, half: 8, skin: 0.1, at: (z) => 4 + 4 * (z / 5) ** 1.4 },
  "bowl on a foot": { kind: "katori", height: 5, half: 5.5, skin: 0.1, solidBelow: 0.9, at: onFoot(cap(5.5, 4.1), 0.9, 2.6) },
  "steel glass": { kind: "glass", height: 11, half: 3.7, skin: 0.08, at: straight(2.8, 3.7, 11) },
  "tea cup": { kind: "cup", height: 6.5, half: 4, skin: 0.3, at: pressed(2.6, 4, 6.5, 1) },
  "shallow plate": { kind: "plate", height: 2, half: 11, skin: 0.1, at: straight(8.5, 11, 2) },
  "big spoon": { kind: "chammach", height: 1.1, half: 3, skin: 0.1, oval: 0.66, at: (z) => 3 * Math.sqrt(1 - (1 - z / 1.1) ** 2) },
};

// What it really holds, level, in ml: the inside, sliced.
export function realVolume({ height, half, skin, solidBelow = 0, oval = 1, at }) {
  const floor = solidBelow + skin;
  const slices = 4000;
  let total = 0;
  for (let i = 0; i < slices; i++) {
    const z = floor + ((height - floor) * (i + 0.5)) / slices;
    const long = Math.max(0, at(z) - skin);
    total += Math.PI * long * Math.max(0, long - half * (1 - oval) * (long / half)) * ((height - floor) / slices);
  }
  return total;
}

const ring = (vessel, z, halfWidth, count, turnDeg = 0) =>
  Array.from({ length: count }, (_, k) => {
    const turn = (k / count) * 2 * Math.PI;
    const long = halfWidth * Math.cos(turn);
    const short = halfWidth * (vessel.oval ?? 1) * Math.sin(turn);
    const c = Math.cos(turnDeg * RAD);
    const s = Math.sin(turnDeg * RAD);
    return [vessel.place[0] + long * c - short * s, vessel.place[1] + z, vessel.place[2] + long * s + short * c];
  });

// Steel hides its own inside bottom: it shows only where the sight line passes inside the rim.
function seenThroughTheOpening(point, vessel, phone) {
  const rimHeight = vessel.place[1] + vessel.height;
  const share = (rimHeight - point[1]) / (phone.position[1] - point[1]);
  const x = point[0] + share * (phone.position[0] - point[0]) - vessel.place[0];
  const z = point[2] + share * (phone.position[2] - point[2]) - vessel.place[2];
  return Math.hypot(x, z) < (vessel.half - vessel.skin) * (vessel.oval ?? 1);
}

// Paints every disc solid, then walks the edge of the paint.
function paintedOutline(vessel, photo, { width, height }) {
  const paint = new Uint8Array(width * height);
  const discs = 160;
  for (let i = 0; i <= discs; i++) {
    const z = (vessel.height * i) / discs;
    fill(paint, ring(vessel, z, Math.max(1e-3, vessel.at(Math.max(z, 1e-4))), 120, vessel.heading).map(photo), width, height);
  }
  const edge = [];
  for (let y = 1; y < height - 1; y++) {
    for (let x = 1; x < width - 1; x++) {
      const here = paint[y * width + x];
      if (here !== paint[y * width + x + 1]) edge.push([x + 1, y + 0.5]);
      if (here !== paint[(y + 1) * width + x]) edge.push([x + 0.5, y + 1]);
    }
  }
  return edge;
}

function fill(paint, polygon, width, height) {
  const ys = polygon.map((p) => p[1]);
  const first = Math.max(0, Math.ceil(Math.min(...ys) - 0.5));
  const last = Math.min(height - 1, Math.floor(Math.max(...ys) - 0.5));
  for (let y = first; y <= last; y++) {
    const crossings = [];
    for (let i = 0; i < polygon.length; i++) {
      const [x1, y1] = polygon[i];
      const [x2, y2] = polygon[(i + 1) % polygon.length];
      if (y1 <= y + 0.5 !== y2 <= y + 0.5) crossings.push(x1 + ((y + 0.5 - y1) * (x2 - x1)) / (y2 - y1));
    }
    crossings.sort((a, b) => a - b);
    for (let i = 0; i + 1 < crossings.length; i += 2) {
      const from = Math.max(0, Math.ceil(crossings[i] - 0.5));
      const to = Math.min(width - 1, Math.floor(crossings[i + 1] - 0.5));
      for (let x = from; x <= to; x++) paint[y * width + x] = 1;
    }
  }
}

// Edge chains of one picture, the way an edge finder would give them: shaky, broken by glare,
// with the inner edge of the rim, the inside bottom, and things on the counter.
export function edgesOf(vessel, phone, chance, options = {}) {
  const { shakePx = 0.4, glare = 0.15, clutter = 4, outline = true, size = PICTURE, projection, seeThrough = false } = options;
  const photo = photographer(phone, projection ?? projectionMatrix(size), size);
  const shaken = (points) => points.map(([x, y]) => [x + shakePx * chance.bell(), y + shakePx * chance.bell()]);
  const inside = ([x, y]) => x > 0 && y > 0 && x < size.width && y < size.height;
  const broken = (points, missing) => {
    const start = Math.floor(chance.next() * points.length);
    const turned = [...points.slice(start), ...points.slice(0, start)];
    const kept = turned.slice(Math.round(missing * points.length));
    const cut = Math.floor(kept.length * (0.3 + 0.4 * chance.next()));
    return [kept.slice(0, cut), kept.slice(cut)];
  };
  const chains = [
    ...broken(ring(vessel, vessel.height, vessel.half, 360, vessel.heading).map(photo), glare),
    ...broken(ring(vessel, vessel.height, vessel.half - vessel.skin, 300, vessel.heading).map(photo), 0.4),
  ];
  const floor = (vessel.solidBelow ?? 0) + vessel.skin;
  const bottom = ring(vessel, floor, Math.max(0.5, vessel.at(floor) - vessel.skin), 200, vessel.heading);
  chains.push(bottom.filter((point) => seeThrough || seenThroughTheOpening(point, vessel, phone)).map(photo));
  if (outline) {
    const edge = paintedOutline(vessel, photo, size);
    chains.push(edge.filter(() => chance.next() > 0.1));
  }
  for (let i = 0; i < clutter; i++) {
    const [x, y, angle] = [chance.next() * size.width, chance.next() * size.height, chance.next() * Math.PI];
    chains.push(Array.from({ length: 80 }, (_, k) => [x + k * 2 * Math.cos(angle), y + k * 2 * Math.sin(angle)]));
  }
  return chains.map((chain) => shaken(chain).filter(inside)).filter((chain) => chain.length > 5);
}

export const onCounter = (name, place = [3, -30, -40], heading = 0) => ({ ...VESSELS[name], name, place, heading });
export const rimMiddle = (vessel) => [vessel.place[0], vessel.place[1] + vessel.height, vessel.place[2]];

// A whole capture. What AR reports is not quite what happened: its centimetre is off by
// trackingScale, every position shakes, it drifts, and its idea of level is off by levelDeg.
export function captureOf(vessel, seed, options = {}) {
  const chance = random(seed);
  const {
    startCm = (vessel.half * 2) / 0.45, moveCm = 12, tiltDeg = 37, frames = 45, trackingScale = 1, shakeCm = 0.1,
    driftCm = 0.15, levelDeg = 0.4, misread = 0, ...edges
  } = options;
  const middle = rimMiddle(vessel);
  const origin = phoneAt(middle, startCm, tiltDeg, 5).position;
  return Array.from({ length: frames }, (_, i) => {
    const part = i / (frames - 1);
    const distance = startCm + moveCm * part ** 1.2;
    const aside = middle.map((value) => value + 0.6 * chance.bell());
    const tilt = tiltDeg + 3 * Math.sin(part * 3);
    const turn = 5 + 4 * part;
    const real = phoneAt(aside, distance, tilt, turn, 2 * Math.sin(part * 5));
    const said = phoneAt(aside, distance, tilt + levelDeg, turn, 2 * Math.sin(part * 5) + levelDeg);
    const position = real.position.map((value, axis) => origin[axis] + (value - origin[axis]) * trackingScale +
      shakeCm * chance.bell() + driftCm * part * [0.6, -0.5, 0.6][axis]);
    const seen = i > 0 && chance.next() < misread ? { ...vessel, half: vessel.half * 0.6, height: vessel.height * 0.4 } : vessel;
    return {
      timeMs: i * 60,
      chains: edgesOf(seen, real, chance, { ...edges, outline: i === 0 }),
      orientation: said.orientation,
      position,
    };
  });
}

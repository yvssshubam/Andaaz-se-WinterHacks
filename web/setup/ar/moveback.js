// Real size from moving the phone back (measuring doc, "Size from moving back (AR)").
//
// The rim's oval says how far the phone is in "half rim widths". AR says how far the phone
// moved in centimetres. Only one real rim width makes the two agree over the whole move:
//   rim middle = phone position + half width * (direction to the rim, in half rim widths)
// Every frame gives that line, so the middle and the half width are a straight-line fit, and
// shakes average out. Sideways movement is in the positions, so it helps and never hurts.

import { add, dot, length, median, subtract, times } from "./linear.js";

const FEWEST_FRAMES = 15;
const SHORTEST_MOVE_CM = 5; // under this the move is mostly hand shake
const WORST_LINE_UP_CM = 0.7; // the frames do not agree on where the katori is
const BLOCKS = 8;

// How wrong the phone's own idea of a centimetre may be, each way, over a good move of 10 cm
// or more. PROVISIONAL: the narrow end of the design's "width about 5 to 10 percent". A
// systematic error like this cannot be seen inside one capture, so it is always added. The
// ruler test (P7, test 3) is the evidence for it. Change it only with the user's approval.
export const TRACKING_ERROR = 0.05;
export const GOOD_MOVE_CM = 10;
export const WIDEST_WIDTH_ERROR = 0.2; // a width less sure than this is no width at all

// frames, oldest first: { position: [x, y, z] in cm, toRim: [x, y, z] in half rim widths },
// both in the world's axes. picture: the frame the shape is read from, one of frames.
export function sizeFromMove(frames, picture = null) {
  if (frames.length < FEWEST_FRAMES) return { problem: "too_few_frames" };
  const whole = fitRobustly(frames);
  if (!whole) return { problem: "moved_too_little" };
  const distances = whole.used.map((frame) => length(frame.toRim)).sort((a, b) => a - b);
  const share = (part) => distances[Math.round(part * (distances.length - 1))];
  const startCm = whole.halfWidthCm * share(0.02);
  const travelCm = whole.halfWidthCm * share(0.98) - startCm;
  if (!(whole.halfWidthCm > 0)) return { problem: "moved_too_little" };
  if (whole.used.length < Math.max(FEWEST_FRAMES, frames.length / 2) || whole.lineUpCm > WORST_LINE_UP_CM) {
    return { problem: "frames_disagree" };
  }
  // The picture took one oval for the rim and the move followed another: neither can be trusted
  if (picture && !whole.used.includes(picture)) return { problem: "picture_does_not_match" };
  if (travelCm < SHORTEST_MOVE_CM) return { problem: "moved_too_little", travelCm };
  return {
    halfWidthCm: whole.halfWidthCm,
    startCm,
    travelCm,
    scatter: scatterOf(whole.used, whole.halfWidthCm),
    framesUsed: whole.used.length,
    lineUpCm: whole.lineUpCm,
  };
}

// Never one number: the outside width of the rim as a range, or null when it is too unsure.
export function widthRange(size, extraError = 0) {
  const shortMove = Math.max(1, GOOD_MOVE_CM / size.travelCm);
  const error = TRACKING_ERROR * shortMove + 2 * size.scatter + extraError;
  if (!(error <= WIDEST_WIDTH_ERROR)) return null;
  const width = 2 * size.halfWidthCm;
  return { low: width * (1 - error), high: width * (1 + error) };
}

function fitRobustly(frames) {
  const firstGuess = guessFromPairs(frames);
  if (firstGuess === null) return null;
  let halfWidthCm = firstGuess;
  let middle = [0, 1, 2].map((axis) => median(frames.map((f) => f.position[axis] + halfWidthCm * f.toRim[axis])));
  let used = frames;
  let lineUpCm = Infinity;
  for (let round = 0; round < 10; round++) {
    const misses = frames.map((f) => length(subtract(add(f.position, times(f.toRim, halfWidthCm)), middle)));
    const usual = Math.max(median(misses), 0.02);
    used = frames.filter((_, i) => misses[i] < 4 * usual);
    const fit = fitLine(used);
    if (!fit) return null;
    ({ halfWidthCm, middle } = fit);
    lineUpCm = usual;
  }
  return { halfWidthCm, used, lineUpCm };
}

// The slope between frames far apart in time. The middle value ignores frames where the rim
// was mistaken for something else.
function guessFromPairs(frames) {
  const apart = Math.floor(frames.length / 3);
  const slopes = [];
  for (let i = 0; i + apart < frames.length; i++) {
    for (let j = i + apart; j < frames.length; j += 3) {
      const moved = subtract(frames[j].position, frames[i].position);
      const changed = subtract(frames[j].toRim, frames[i].toRim);
      if (length(changed) > 0.05) slopes.push(-dot(moved, changed) / dot(changed, changed));
    }
  }
  return slopes.length < 10 ? null : median(slopes);
}

// Least squares. A far frame counts less: there the same pixel error is more centimetres.
function fitLine(frames) {
  const weights = frames.map((f) => 1 / dot(f.toRim, f.toRim));
  const total = weights.reduce((a, b) => a + b, 0);
  const meanOf = (key) => [0, 1, 2].map((axis) => frames.reduce((sum, f, i) => sum + weights[i] * f[key][axis], 0) / total);
  const meanPosition = meanOf("position");
  const meanToRim = meanOf("toRim");
  let both = 0;
  let spread = 0;
  frames.forEach((f, i) => {
    const changed = subtract(f.toRim, meanToRim);
    both += weights[i] * dot(subtract(f.position, meanPosition), changed);
    spread += weights[i] * dot(changed, changed);
  });
  if (!(spread > 1e-9)) return null;
  const halfWidthCm = -both / spread;
  return { halfWidthCm, middle: add(meanPosition, times(meanToRim, halfWidthCm)) };
}

// How much the answer changes when an eighth of the move is left out (a block jackknife), as
// a share of the answer. Neighbouring frames shake together, so whole blocks are left out.
function scatterOf(frames, halfWidthCm) {
  const answers = [];
  for (let block = 0; block < BLOCKS; block++) {
    const fit = fitLine(frames.filter((_, i) => Math.floor((i * BLOCKS) / frames.length) !== block));
    if (!fit) return Infinity;
    answers.push(fit.halfWidthCm);
  }
  const mean = answers.reduce((a, b) => a + b, 0) / BLOCKS;
  const variance = ((BLOCKS - 1) / BLOCKS) * answers.reduce((sum, answer) => sum + (answer - mean) ** 2, 0);
  return Math.sqrt(variance) / halfWidthCm;
}

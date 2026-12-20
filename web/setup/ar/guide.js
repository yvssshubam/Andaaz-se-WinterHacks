// What the capture screen tells her, and when the picture takes itself (measuring doc, "The
// capture screen" and "Guiding the angle"). Only codes come out of here, never a number for her:
// the page turns a hint code into its approved words.

export const TILT_BAND = [30, 45]; // degrees above the counter
const TILT_BAR = [15, 60]; // the ends of the short bar on the screen edge
// How wide the rim is on the screen when it touches the fixed lines (share of the narrow side)
export const RIM_ON_LINES = [0.45, 0.72];
const SMALLEST_RIM = 0.22;
const TOO_CLOSE_TO_FOCUS_CM = 15; // ASSUMPTION: phones focus from about 10 cm. Try in the phone test
const OFF_CENTRE = 0.12;
const OVAL_AGREES_DEG = 6; // a correct oval and the phone's own tilt differ by a degree or two
const MOST_GLARE = 0.25;
const STEADY_MS = 500;
const STEADY_MOVE_CM = 0.6;
const STEADY_TILT_DEG = 2;
const ENOUGH_MOVE_CM = 10;
const ENOUGH_SHRINK = 1.4; // how many times further away than at the start
const STALLED_MS = 1500;
const LOST_MS = 1500;

export function tiltDot(tiltDeg) {
  const share = (tiltDeg - TILT_BAR[0]) / (TILT_BAR[1] - TILT_BAR[0]);
  return { place: Math.max(0, Math.min(1, share)), green: inBand(tiltDeg) };
}

const inBand = (tiltDeg) => tiltDeg >= TILT_BAND[0] && tiltDeg <= TILT_BAND[1];

// The one thing to fix first, or null when angle, fit and light are all right.
// view: { tracking, tiltDeg, surfaceCm, lens, rim, round, ovalTiltDeg, blurry, glareShare }
export function firstHint(view) {
  if (!view.tracking) return "needs_cloth"; // a plain glossy counter gives AR nothing to follow
  if (!Number.isFinite(view.tiltDeg)) return "hold_still";
  if (view.tiltDeg > TILT_BAND[1]) return "tilt_a_little";
  if (view.tiltDeg < TILT_BAND[0]) return "from_above";
  if (view.blurry) return "hold_still";
  if (view.glareShare > MOST_GLARE) return "glare";
  if (!view.rim) return "show_the_rim";
  if (view.rim.cutOff) return "a_bit_back";
  const narrowSide = Math.min(view.lens.width, view.lens.height);
  const rimShare = (2 * view.rim.ellipse.a) / narrowSide;
  if (rimShare > RIM_ON_LINES[1]) return "a_bit_back";
  if (rimShare < RIM_ON_LINES[0] && !asCloseAsItCanFocus(view, rimShare)) return "closer";
  const { cx, cy } = view.rim.ellipse;
  if (Math.hypot(cx - view.lens.width / 2, cy - view.lens.height / 2) > OFF_CENTRE * narrowSide) return "to_the_lines";
  if (view.round && !ovalAgrees(view)) return "hold_still"; // it found some other oval
  return null;
}

// A small katori cannot fill the lines without going out of focus, so it is taken smaller.
const asCloseAsItCanFocus = (view, rimShare) => view.surfaceCm <= TOO_CLOSE_TO_FOCUS_CM && rimShare >= SMALLEST_RIM;

// The second check: the oval gets flatter as she tilts lower, so it gives the angle on its own.
export const ovalAgrees = (view) => Math.abs(view.ovalTiltDeg - view.tiltDeg) <= OVAL_AGREES_DEG;

// One capture, frame by frame: "fit" (rim to the lines), then "move_back", then "done".
export class CaptureGuide {
  phase = "fit";
  #recent = [];
  #start = null;
  #furthest = { moved: 0, at: 0 };
  #lastSeen = 0;

  // frame: the view above, plus { timeMs, position: [x, y, z] in cm }.
  // takePicture is true on exactly one frame. keepFrame: use this one for the size.
  see(frame) {
    const dot = tiltDot(frame.tiltDeg);
    if (this.phase === "fit") return { dot, keepFrame: false, ...this.#fit(frame) };
    if (this.phase === "move_back") return { dot, takePicture: false, ...this.#moveBack(frame) };
    return { dot, phase: "done", hint: null, green: true, takePicture: false, keepFrame: false };
  }

  #fit(frame) {
    const hint = firstHint(frame);
    if (hint) {
      this.#recent = [];
      return { phase: "fit", hint, green: false, takePicture: false };
    }
    this.#recent = this.#recent.filter((old) => frame.timeMs - old.timeMs <= STEADY_MS * 1.5);
    this.#recent.push({ timeMs: frame.timeMs, position: frame.position, tiltDeg: frame.tiltDeg });
    if (!this.#steady(frame)) {
      const waited = frame.timeMs - this.#recent[0].timeMs >= STEADY_MS;
      return { phase: "fit", hint: waited ? "hold_still" : null, green: false, takePicture: false };
    }
    this.phase = "move_back";
    this.#start = { position: frame.position, a: frame.rim.ellipse.a };
    this.#furthest = { moved: 0, at: frame.timeMs };
    this.#lastSeen = frame.timeMs;
    return { phase: "move_back", hint: "move_back", green: true, takePicture: true, keepFrame: true };
  }

  #steady(frame) {
    if (frame.timeMs - this.#recent[0].timeMs < STEADY_MS) return false;
    return this.#recent.every((old) => apart(old.position, frame.position) <= STEADY_MOVE_CM &&
      Math.abs(old.tiltDeg - frame.tiltDeg) <= STEADY_TILT_DEG);
  }

  #moveBack(frame) {
    const usable = Boolean(frame.tracking && frame.rim && !frame.rim.cutOff && !frame.blurry);
    if (!usable) {
      if (frame.timeMs - this.#lastSeen <= LOST_MS) {
        return { phase: "move_back", hint: frame.blurry ? "hold_still" : "move_back", green: true, keepFrame: false };
      }
      this.#startAgain(); // the old frames belong to a picture that is lost
      return { phase: "fit", hint: frame.tracking ? "show_the_rim" : "needs_cloth", green: false, keepFrame: false, startedAgain: true };
    }
    this.#lastSeen = frame.timeMs;
    const moved = apart(this.#start.position, frame.position);
    const shrunk = this.#start.a / frame.rim.ellipse.a;
    if (moved >= ENOUGH_MOVE_CM && shrunk >= ENOUGH_SHRINK) {
      this.phase = "done";
      return { phase: "done", hint: null, green: true, keepFrame: true };
    }
    if (moved > this.#furthest.moved + 0.7) this.#furthest = { moved, at: frame.timeMs };
    const stalled = frame.timeMs - this.#furthest.at > STALLED_MS;
    return { phase: "move_back", hint: stalled ? "move_back_more" : "move_back", green: true, keepFrame: true };
  }

  #startAgain() {
    this.phase = "fit";
    this.#recent = [];
    this.#start = null;
  }
}

const apart = (one, other) => Math.hypot(...one.map((value, i) => value - other[i]));

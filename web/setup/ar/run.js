// One capture from start to result, without the camera or the screen: each frame's edges and pose
// go in, the hint for her comes out, and at the end the result. capture.js feeds it on the phone.

import { tiltOfPose } from "./camera.js";
import { CaptureGuide } from "./guide.js";
import { measure, readFrame } from "./measure.js";
import { UTENSILS } from "./utensils.js";

export class CaptureRun {
  near = null; // the rim in the last frame
  #guide = new CaptureGuide();
  #picture = null;
  #sizes = [];

  constructor(kindName) {
    this.kindName = kindName;
  }

  // frame: { chains, lens, orientation, position (cm), timeMs, tracking, surfaceCm, blurry, glareShare }
  see(frame) {
    const reading = frame.tracking ? readFrame(frame, this.kindName, this.near) : null;
    this.near = reading?.rim.ellipse ?? null;
    const view = this.#guide.see({
      ...frame,
      tiltDeg: tiltOfPose(frame.orientation),
      rim: reading?.rim ?? null,
      round: UTENSILS[this.kindName].round,
      ovalTiltDeg: reading?.ovalTiltDeg ?? null,
    });
    if (view.startedAgain) {
      this.#picture = null;
      this.#sizes = [];
    }
    if (view.takePicture) this.#picture = { frame, reading };
    if (view.keepFrame && reading) this.#sizes.push(reading.forSize);
    const result = view.phase === "done" && this.#picture
      ? measure(this.kindName, this.#picture.frame, this.#picture.reading, this.#sizes)
      : null;
    return { phase: view.phase, hint: view.hint, green: view.green, dot: view.dot, result };
  }
}

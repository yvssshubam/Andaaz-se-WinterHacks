// The whole calculation for one capture, from edges and poses to the result. Pure maths: the live
// capture calls it, and so do the tests, so what is tested is what runs on the phone.

import { tiltOfPose, toWorld, upInCamera } from "./camera.js";
import { findRim, rimPose } from "./rim.js";
import { sizeFromMove } from "./moveback.js";
import { shapeFromOutline } from "./shape.js";
import { captureResult } from "./result.js";
import { UTENSILS } from "./utensils.js";

// One camera frame: { chains, lens, orientation, position (cm) }. Null when no rim is seen.
export function readFrame(frame, kindName, near = null) {
  const { round } = UTENSILS[kindName];
  const up = upInCamera(frame.orientation);
  const rim = findRim(frame.chains, { lens: frame.lens, up, round, near });
  const pose = rim && rimPose(frame.lens, rim.ellipse, up, round);
  if (!pose) return null;
  return {
    rim,
    pose,
    ovalTiltDeg: pose.ovalTiltDeg ?? null,
    tiltDeg: tiltOfPose(frame.orientation),
    forSize: { position: frame.position, toRim: toWorld(frame.orientation, pose.centre) },
  };
}

// picture: the frame that took itself, and its reading. sizeFrames: "forSize" of every kept frame,
// the picture's own included.
export function measure(kindName, picture, reading, sizeFrames) {
  const kind = UTENSILS[kindName];
  const size = sizeFromMove(sizeFrames, reading.forSize);
  if (size.problem === "picture_does_not_match") return captureResult(kindName, size, size); // no shape either
  const shape = shapeFromOutline(picture.chains, {
    lens: picture.lens, ellipse: reading.rim.ellipse, pose: reading.pose, kind,
  });
  return captureResult(kindName, size, shape);
}

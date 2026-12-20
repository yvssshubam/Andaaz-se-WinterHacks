// The one thing the AR capture hands over: a size as a range with its source, in the shape
// UtensilSize in backend/andaaz/contracts.py takes. No picture, no frame, no phone position, and
// never a middle value: there is no field for one.

import { widthRange } from "./moveback.js";
import { UTENSILS } from "./utensils.js";

const SOURCE = "ar_capture";

// size: from sizeFromMove. shape: from shapeFromOutline. Either may be { problem }.
export function captureResult(kindName, size, shape) {
  const kind = UTENSILS[kindName];
  if (!kind) throw new Error(`no shape model for ${kindName}`);
  if (shape.problem) return { state: "unknown", utensil: kindName, problem: shape.problem };
  const form = { utensil: kindName, ...shapeFields(shape), wall: shape.wall, foot: shape.foot };
  const width = size.problem ? null : widthRange(size, kind.extraWidthError);
  if (!width) {
    // Counts as unknown for grams: she can try again, or her hand or her answer sizes it later
    return { state: "shape_known_width_unknown", ...form, problem: size.problem ?? "width_not_sure" };
  }
  const inside = (outsideCm, walls) => Math.max(0, outsideCm - walls * kind.thickestWallCm);
  const depth = { low: inside(width.low * shape.depthLow, 1), high: width.high * shape.depthHigh };
  // The lowest volume: every error at its low end at once, and the thickest wall
  const insideWidthLow = inside(width.low, 2);
  const depthKept = depth.low / (width.low * shape.depthLow);
  const low = outward(shape.low * width.low * insideWidthLow ** 2 * depthKept, Math.floor);
  const high = outward(shape.high * width.high ** 3, Math.ceil);
  if (!(low > 0 && low < high)) {
    return { state: "shape_known_width_unknown", ...form, problem: "width_not_sure" };
  }
  return {
    state: "approximate",
    low,
    high,
    measure: "ml",
    source: SOURCE,
    ...form,
    width_cm: rounded(width),
    depth_cm: rounded(depth),
  };
}

function shapeFields({ low, high }) {
  const middle = (low + high) / 2;
  return { shape: Number(middle.toFixed(3)), shape_error: Number((Math.ceil(((high - low) / 2) * 1000) / 1000).toFixed(3)) };
}

// Always away from the middle, so rounding never makes the range narrower.
function outward(ml, round) {
  const step = ml < 50 ? 1 : ml < 200 ? 5 : 10;
  return round(ml / step) * step;
}

const rounded = ({ low, high }) => ({
  low: Number((Math.floor(low * 10) / 10).toFixed(1)),
  high: Number((Math.ceil(high * 10) / 10).toFixed(1)),
});

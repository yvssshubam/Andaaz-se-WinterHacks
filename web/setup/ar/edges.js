// One camera picture into edge chains with OpenCV.js, plus how blurred and how glary it is.
// cv is handed in, so the tests run this with the real library and a made-up picture.

const CANNY_LOW = 40;
const CANNY_HIGH = 100;
const SHORTEST_CHAIN = 20;
const BLURRY_BELOW = 20; // variance of the Laplacian. ASSUMPTION: check in the phone test
const GLARE_ABOVE = 245; // grey level of a burnt-out spot

// rgba: width * height * 4 bytes, top row first. near: the last rim oval, to judge glare there.
export function edgeChains(cv, rgba, width, height, near = null) {
  const made = [];
  const keep = (thing) => (made.push(thing), thing);
  try {
    const picture = keep(new cv.Mat(height, width, cv.CV_8UC4));
    picture.data.set(rgba);
    const grey = keep(new cv.Mat());
    cv.cvtColor(picture, grey, cv.COLOR_RGBA2GRAY);
    const glareShare = shareOfGlare(grey.data, width, height, near);
    const smooth = keep(new cv.Mat());
    cv.GaussianBlur(grey, smooth, new cv.Size(5, 5), 0);
    const sharp = keep(new cv.Mat());
    cv.Laplacian(smooth, sharp, cv.CV_16S);
    const mean = keep(new cv.Mat());
    const spread = keep(new cv.Mat());
    cv.meanStdDev(sharp, mean, spread);
    const edges = keep(new cv.Mat());
    cv.Canny(smooth, edges, CANNY_LOW, CANNY_HIGH);
    const contours = keep(new cv.MatVector());
    const family = keep(new cv.Mat());
    cv.findContours(edges, contours, family, cv.RETR_LIST, cv.CHAIN_APPROX_NONE);
    const chains = [];
    for (let i = 0; i < contours.size(); i++) {
      const contour = contours.get(i);
      const points = contour.data32S;
      if (points.length >= 2 * SHORTEST_CHAIN) {
        chains.push(Array.from({ length: points.length / 2 }, (_, k) => [points[2 * k], points[2 * k + 1]]));
      }
      contour.delete();
    }
    return { chains, blurry: spread.data64F[0] ** 2 < BLURRY_BELOW, glareShare };
  } finally {
    for (const thing of made) thing.delete();
  }
}

// The share of burnt-out pixels around the rim, or in the middle of the screen before one is seen.
function shareOfGlare(grey, width, height, near) {
  const [cx, cy, half] = near ? [near.cx, near.cy, near.a] : [width / 2, height / 2, width / 4];
  let bright = 0;
  let seen = 0;
  for (let y = Math.max(0, Math.floor(cy - half)); y < Math.min(height, cy + half); y += 2) {
    for (let x = Math.max(0, Math.floor(cx - half)); x < Math.min(width, cx + half); x += 2) {
      seen++;
      if (grey[y * width + x] > GLARE_ABOVE) bright++;
    }
  }
  return seen ? bright / seen : 0;
}

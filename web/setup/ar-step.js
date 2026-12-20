// The AR step of utensil setup (measuring doc, "Measuring a utensil: AR capture at setup").
//
// The live capture (WebXR session, OpenCV.js rim edges, the guide on screen) is S17 gate 2 and waits
// for the P7 phone tests. It will be ./ar/capture.js and export
//     runCapture({ kind, container, onResult })
// and call onResult(result) with the object captureResult() in ./ar/result.js makes. Until that file
// exists, loadCapture() finds nothing, and the page shows no AR step at all: nothing is faked.

export async function loadCapture() {
  try {
    return await import("./ar/capture.js");
  } catch {
    return null;
  }
}

// Offered only when the capture code exists AND this phone can run an AR session. A phone without
// AR gets no button, no message and no install prompt (the plain photo path is the whole step).
export async function arAvailable(loadCaptureFunction = loadCapture, xr = globalThis.navigator?.xr) {
  if (!xr?.isSessionSupported) return false;
  try {
    if (!(await xr.isSessionSupported("immersive-ar"))) return false;
  } catch {
    return false;
  }
  return Boolean(await loadCaptureFunction());
}

// What the capture hands back is sent as it is: the size state on the server is decided there.
export function sendResult(api, cookId, utensilId, result) {
  return api.sendSize(cookId, utensilId, result);
}

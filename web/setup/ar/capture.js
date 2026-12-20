// The live AR capture: WebXR with the raw camera picture, OpenCV.js edges, and the guide on the
// screen. No picture or frame is kept or sent: only the result of run.js leaves this file.

import { S } from "../../js/strings.js";
import { lensFromProjection } from "./camera.js";
import { edgeChains } from "./edges.js";
import { RIM_ON_LINES } from "./guide.js";
import { CaptureRun } from "./run.js";

const OPENCV_URL = new URL("../../vendor/opencv.js", import.meta.url).href;
const LONG_SIDE = 1280; // the camera picture is shrunk to this before looking for edges
const BETWEEN_LOOKS_MS = 90;
const SQUARE_PIXELS_WITHIN = 0.03;

let openCv = null;

export function loadOpenCv(doc = globalThis.document) {
  openCv ??= new Promise((resolve, reject) => {
    const script = doc.createElement("script");
    script.src = OPENCV_URL;
    script.onerror = () => reject(new Error("opencv not loaded"));
    script.onload = () => {
      const cv = globalThis.cv;
      // Some builds are a "thenable" that must not be awaited as it is
      if (typeof cv.then === "function") cv.then((ready) => { delete ready.then; resolve(ready); });
      else if (cv.Mat) resolve(cv);
      else cv.onRuntimeInitialized = () => resolve(cv);
    };
    doc.head.append(script);
  }).catch((error) => { openCv = null; throw error; });
  return openCv;
}

export async function runCapture({ kind, container, onResult }) {
  const element = (tag, className, text = "") => {
    const made = document.createElement(tag);
    made.className = className;
    made.textContent = text;
    return made;
  };
  const note = element("p", "note", S.arLoading);
  const start = element("button", "", S.arStart);
  start.type = "button";
  start.disabled = true;
  const teaching = element("div", "ar-teach");
  teaching.append(element("div", "ar-teach-bowl"), element("div", "ar-teach-phone"));
  const overlay = element("div", "ar-overlay");
  const lines = [0, 1].map(() => element("div", "ar-line"));
  const bar = element("div", "ar-bar");
  const dot = element("div", "ar-dot");
  bar.append(dot);
  const hint = element("p", "ar-hint");
  const cancel = element("button", "quiet", S.back);
  cancel.type = "button";
  overlay.append(...lines, bar, hint, cancel);
  overlay.hidden = true;
  container.replaceChildren(note, teaching, start, overlay);

  const share = (RIM_ON_LINES[0] + RIM_ON_LINES[1]) / 2;
  lines[0].style.left = `${50 - 50 * share}%`;
  lines[1].style.left = `${50 + 50 * share}%`;

  let cv;
  try {
    cv = await loadOpenCv();
  } catch {
    note.textContent = S.arFailed;
    return;
  }
  note.textContent = S.arTeach;
  start.disabled = false;

  // The session must be asked for straight from her tap, or Chrome refuses it
  start.addEventListener("click", async () => {
    start.disabled = true;
    try {
      const result = await oneSession(cv, kind, { overlay, lines, hint, dot, cancel });
      if (result) showResult(result);
      else note.textContent = S.arTeach;
    } catch (error) {
      console.error("AR capture:", error.message);
      note.textContent = `${S.arFailed} (${error.message})`;
    }
    start.disabled = false;
  });

  function showResult(result) {
    start.textContent = S.tryAgain;
    if (result.state === "unknown") {
      note.textContent = `${S.arNotMeasured} (${result.problem})`;
      return;
    }
    note.textContent = result.state === "approximate"
      ? S.sizeApproximate(result.low, result.high) : `${S.arWidthUnknown} (${result.problem})`;
    const save = element("button", "", S.save);
    save.type = "button";
    save.addEventListener("click", () => { save.disabled = true; onResult(result); });
    start.before(save);
    start.addEventListener("click", () => save.remove(), { once: true });
  }
}

async function oneSession(cv, kind, screen) {
  const gl = document.createElement("canvas").getContext("webgl", { xrCompatible: true });
  const session = await navigator.xr.requestSession("immersive-ar", {
    requiredFeatures: ["camera-access", "dom-overlay"],
    optionalFeatures: ["hit-test"],
    domOverlay: { root: screen.overlay },
  });
  screen.overlay.hidden = false;
  const stop = () => session.end();
  screen.cancel.addEventListener("click", stop);
  try {
    session.updateRenderState({ baseLayer: new XRWebGLLayer(session, gl) });
    const space = await session.requestReferenceSpace("local");
    const surfaces = session.requestHitTestSource
      ? await session.requestReferenceSpace("viewer")
        .then((viewer) => session.requestHitTestSource({ space: viewer })).catch(() => null)
      : null;
    const binding = new XRWebGLBinding(session, gl);
    const shrink = shrinker(gl);
    const run = new CaptureRun(kind);
    return await new Promise((resolve, reject) => {
      let lookedAt = 0;
      session.addEventListener("end", () => resolve(null));
      const each = (timeMs, xrFrame) => {
        session.requestAnimationFrame(each);
        try {
          const pose = xrFrame.getViewerPose(space);
          let shot = null;
          if (pose && timeMs - lookedAt >= BETWEEN_LOOKS_MS) {
            lookedAt = timeMs;
            const view = pose.views[0];
            if (!view.camera) throw new Error("no camera picture");
            const scale = Math.min(1, LONG_SIDE / Math.max(view.camera.width, view.camera.height));
            const width = Math.round(view.camera.width * scale);
            const height = Math.round(view.camera.height * scale);
            const rgba = shrink(binding.getCameraImage(view.camera), width, height);
            shot = { view, width, height, rgba };
          }
          gl.bindFramebuffer(gl.FRAMEBUFFER, session.renderState.baseLayer.framebuffer);
          gl.clearColor(0, 0, 0, 0);
          gl.clear(gl.COLOR_BUFFER_BIT);
          if (!shot) return;

          const lens = lensFromProjection(shot.view.projectionMatrix, shot.width, shot.height);
          // The size is wrong if the picture and the view do not cover the same scene
          if (Math.abs(lens.fx / lens.fy - 1) > SQUARE_PIXELS_WITHIN) {
            throw new Error(`camera shape ${lens.fx.toFixed(0)}/${lens.fy.toFixed(0)}`);
          }
          const hit = surfaces && xrFrame.getHitTestResults(surfaces)[0]?.getPose(space);
          const at = shot.view.transform.position;
          const seen = run.see({
            ...edgeChains(cv, shot.rgba, shot.width, shot.height, run.near),
            lens,
            orientation: shot.view.transform.orientation,
            position: [at.x * 100, at.y * 100, at.z * 100],
            timeMs,
            tracking: !pose.emulatedPosition,
            surfaceCm: hit ? 100 * Math.hypot(hit.transform.position.x - at.x,
              hit.transform.position.y - at.y, hit.transform.position.z - at.z) : undefined,
          });
          screen.hint.textContent = seen.hint ? S.arHints[seen.hint] : "";
          screen.dot.style.top = `${100 * (1 - seen.dot.place)}%`;
          screen.dot.classList.toggle("ok", seen.dot.green);
          for (const line of screen.lines) line.classList.toggle("ok", seen.green);
          if (seen.result) {
            resolve(seen.result);
            session.end();
          }
        } catch (error) {
          reject(error);
          session.end();
        }
      };
      session.requestAnimationFrame(each);
    });
  } finally {
    screen.overlay.hidden = true;
    screen.cancel.removeEventListener("click", stop);
    session.end().catch(() => {});
  }
}

// Draws the camera texture small, upside down, and reads it back: the top row comes first.
function shrinker(gl) {
  const compile = (type, source) => {
    const shader = gl.createShader(type);
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    return shader;
  };
  const program = gl.createProgram();
  gl.attachShader(program, compile(gl.VERTEX_SHADER,
    "attribute vec2 p; varying vec2 uv; void main() { uv = vec2(p.x, -p.y) * 0.5 + 0.5; gl_Position = vec4(p, 0.0, 1.0); }"));
  gl.attachShader(program, compile(gl.FRAGMENT_SHADER,
    "precision mediump float; varying vec2 uv; uniform sampler2D camera; void main() { gl_FragColor = texture2D(camera, uv); }"));
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error("camera shader");
  const corners = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, corners);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
  const target = gl.createFramebuffer();
  const small = gl.createTexture();
  let size = "";
  let bytes = null;
  return (texture, width, height) => {
    if (size !== `${width}x${height}`) {
      size = `${width}x${height}`;
      bytes = new Uint8Array(width * height * 4);
      gl.bindTexture(gl.TEXTURE_2D, small);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, width, height, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
      gl.bindFramebuffer(gl.FRAMEBUFFER, target);
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, small, 0);
    }
    gl.bindFramebuffer(gl.FRAMEBUFFER, target);
    gl.viewport(0, 0, width, height);
    gl.useProgram(program);
    gl.bindBuffer(gl.ARRAY_BUFFER, corners);
    const place = gl.getAttribLocation(program, "p");
    gl.enableVertexAttribArray(place);
    gl.vertexAttribPointer(place, 2, gl.FLOAT, false, 0, 0);
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, texture);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    gl.readPixels(0, 0, width, height, gl.RGBA, gl.UNSIGNED_BYTE, bytes);
    return bytes;
  };
}

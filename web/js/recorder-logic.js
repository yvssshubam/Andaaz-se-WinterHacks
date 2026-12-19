// The numbers behind the recording screen, kept apart from the screen so they can be tested.

export const PART_SECONDS = 10 * 60;
export const CUE_SECONDS = 9 * 60; // "1 minute left, finish this step"
export const SOFT_CAP_SECONDS = 12 * 60; // asks her to stop, never cuts her off
export const AUTO_NEXT_SECONDS = 14.5 * 60; // the server takes parts up to 15 minutes, so this is the last resort

const two = (n) => String(n).padStart(2, "0");
const clock = (seconds) => `${two(Math.floor(seconds / 60))}:${two(Math.floor(seconds % 60))}`;

// What the timer and the cue say at this many seconds into a part.
export function timerView(elapsedSeconds) {
  const over = elapsedSeconds >= PART_SECONDS;
  let cue = null;
  if (elapsedSeconds >= AUTO_NEXT_SECONDS) cue = "autoNext";
  else if (elapsedSeconds >= SOFT_CAP_SECONDS) cue = "softCap";
  else if (elapsedSeconds >= CUE_SECONDS) cue = "oneMinute";
  return {
    over,
    cue,
    text: over ? `+${clock(elapsedSeconds - PART_SECONDS)}` : clock(PART_SECONDS - elapsedSeconds),
    autoNext: elapsedSeconds >= AUTO_NEXT_SECONDS,
  };
}

export const MAX_WHOLE_MINUTES = 60; // the server's cap too (CLAUDE.md section 4)
export const UPLOAD_EXTENSIONS = ["mp4", "mov", "m4a", "mp3", "ogg", "wav", "webm"];

export function extensionOf(fileName) {
  const dot = fileName.lastIndexOf(".");
  const extension = dot < 0 ? "" : fileName.slice(dot + 1).toLowerCase();
  return UPLOAD_EXTENSIONS.includes(extension) ? extension : null;
}

// Checked before a single byte goes up. Refuses only when the length is KNOWN and over the cap.
// When the browser cannot read the length, the upload is allowed and the server's audio step
// checks the real length (and fails the part with the same message if it is over).
export function lengthProblem(durationSeconds, minutesAlreadyOnRecipe = 0) {
  if (!Number.isFinite(durationSeconds) || durationSeconds <= 0) return null;
  const total = minutesAlreadyOnRecipe + durationSeconds / 60;
  if (total > MAX_WHOLE_MINUTES) return { kind: "tooLong", minutes: Math.ceil(total) };
  return null;
}

// The minutes the server is told. With an unknown length, all the room that is left: the server
// refuses a part over the cap, and the real length is measured from the audio.
export function minutesToClaim(durationSeconds, minutesAlreadyOnRecipe = 0) {
  if (Number.isFinite(durationSeconds) && durationSeconds > 0) return durationSeconds / 60;
  return Math.max(1, MAX_WHOLE_MINUTES - Math.ceil(minutesAlreadyOnRecipe));
}

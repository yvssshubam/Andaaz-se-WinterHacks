// After Finish: wait for the server's answer on the length of files the browser could not read.
// It never turns a slow answer into an error: when the wait runs out she is told to look again later.
import { S } from "./strings.js";

export const WATCH_ATTEMPTS = 60;
export const WATCH_INTERVAL_MS = 5000; // 60 x 5 s = 5 minutes
const WORKING = ["uploading", "processing"];

export function failureNotice(state) {
  const failed = state.parts.find((part) => part.failure_code === "over_60_minutes");
  return failed ? S.tooLong(failed.failure_minutes ?? 60) : null;
}

// Returns { kind: "failed", notice } | { kind: "checked" } | { kind: "timeout", notice }.
export async function watchAudioCheck({ getState, sleep, attempts = WATCH_ATTEMPTS, intervalMs = WATCH_INTERVAL_MS }) {
  for (let attempt = 0; attempt < attempts; attempt += 1) {
    let state;
    try {
      state = await getState();
    } catch {
      break; // cannot reach the server now: the same calm message, the recording stays
    }
    const notice = failureNotice(state);
    if (notice) return { kind: "failed", notice };
    if (state.parts.every((part) => !WORKING.includes(part.status))) return { kind: "checked" };
    await sleep(intervalMs);
  }
  return { kind: "timeout", notice: S.stillWorking };
}

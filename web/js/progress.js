// What to show after Finish, worked out from the server's state alone. No page code here, so a
// test can check every state. A model that is off or out of requests is a normal state, never an error.

const WORKING = ["uploading", "processing", "retrying", "audio_ready", "transcribing", "labelled"];

// Returns { kind, failed, noSpeech, rulesOnly }.
//   kind: "ready" | "run_failed" | "making" | "part_failed" | "parts_running" | "waiting"
export function screenFor(state) {
  const parts = state.parts ?? [];
  const failed = parts.filter((part) => part.status === "failed" && !part.left_out && part.failure_code !== "over_60_minutes");
  const noSpeech = parts.filter((part) => part.no_speech && !part.left_out).map((part) => part.part_number);
  const rulesOnly = state.model === "rules_only";
  const base = { failed, noSpeech, rulesOnly };
  if (state.status === "review" || state.status === "published") return { kind: "ready", ...base };
  if (state.status === "finish_failed") return { kind: "run_failed", ...base };
  if (state.status === "processing") return { kind: "making", ...base };
  if (failed.length) return { kind: "part_failed", ...base };
  if (parts.some((part) => WORKING.includes(part.status))) return { kind: "parts_running", ...base };
  return { kind: "waiting", ...base };
}

// The screen is drawn again only when this changes, so a tap is never lost to a redraw.
export function progressKey(view) {
  return JSON.stringify([view.kind, view.rulesOnly, view.noSpeech,
    view.failed.map((part) => [part.part_number, part.retries_left])]);
}

// She may go on without a part only while another part is still good.
export function canLeaveOut(state, part) {
  return (state.parts ?? []).some((other) => other.part_number !== part.part_number && other.status !== "failed");
}

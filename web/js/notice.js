// The model notice. Every way into recording or uploading shows it first, unless the API has said
// the model is off. Anything else (on, nothing said, something unknown) shows it: if unsure, show it.
import { S } from "./strings.js";

export function modelNoticeFor(modelSetting) {
  return modelSetting === "off" ? null : S.modelNotice;
}

import type { TappedToRecord } from "../wire/session_messages";
import { connectionAddress, type Effect } from "./effect";
import { type Beginning, machine, type StateOf, type StepTo, stays } from "./machine";

type RecorderStands =
  | { readonly kind: "waiting" }
  | { readonly kind: "reading" }
  | { readonly kind: "ready" }
  | { readonly kind: "record_starting" }
  | { readonly kind: "not_allowed" }
  | { readonly kind: "off_but_wanted" }
  | { readonly kind: "recording" };

interface RecorderLeadsTo {
  readonly waiting: "reading" | "record_starting";
  readonly reading: "record_starting";
  readonly ready: "record_starting";
  readonly record_starting: "recording" | "not_allowed" | "off_but_wanted";
  readonly not_allowed: "record_starting";
  readonly off_but_wanted: "record_starting";
  readonly recording: "ready" | "off_but_wanted";
}

export type RecorderPart = StateOf<RecorderStands>;

export type RecorderAt<Kind extends RecorderPart["kind"]> = Extract<RecorderPart, { readonly kind: Kind }>;

const lettingGo: Effect = { kind: "let_go", connection: "audio" };

const { begins, goes } = machine<RecorderStands, RecorderLeadsTo, "waiting">({
  waiting: [],
  reading: [],
  ready: [],
  record_starting: [lettingGo],
  not_allowed: [],
  off_but_wanted: [],
  recording: [lettingGo],
});

export function micWanted({ kind }: RecorderPart): boolean {
  switch (kind) {
    case "record_starting":
    case "recording":
      return true;
    case "waiting":
    case "reading":
    case "ready":
    case "not_allowed":
    case "off_but_wanted":
      return false;
  }
}

export const recorderWaiting: Beginning<RecorderAt<"waiting">> = begins({ kind: "waiting" }, []);

export const recorderExplained = (was: RecorderAt<"waiting">): StepTo<RecorderAt<"reading">> =>
  goes(was, { kind: "reading" }, []);

const rawMic: MediaTrackConstraints = { echoCancellation: false, noiseSuppression: false, autoGainControl: false };

export const recorderAsked = (
  was: RecorderAt<"waiting" | "reading" | "ready" | "not_allowed" | "off_but_wanted">,
  sessionAddress: string,
): StepTo<RecorderAt<"record_starting">> =>
  goes(was, { kind: "record_starting" }, [
    { kind: "record", connection: "audio", mic: rawMic, address: connectionAddress("audio", sessionAddress) },
  ]);

type RecorderTells = Pick<TappedToRecord, "audio_key" | "rate" | "at">;

export const recorderStarted = (
  was: RecorderAt<"record_starting">,
  told: RecorderTells,
): StepTo<RecorderAt<"recording">> =>
  goes(was, { kind: "recording" }, [
    { kind: "tell_session", connection: "audio", message: { kind: "tapped_to_record", ...told } },
  ]);

export const recorderHeard = (was: RecorderAt<"recording">, samples: Float32Array): StepTo<RecorderAt<"recording">> =>
  stays(was, [{ kind: "send_audio", connection: "audio", frame: audioFrame(samples) }]);

const FULL_SCALE = 32_768;

function audioFrame(samples: Float32Array): ArrayBuffer {
  const frame = new DataView(new ArrayBuffer(samples.length * Int16Array.BYTES_PER_ELEMENT));
  samples.forEach((sample, index) => {
    const whole = Math.max(-FULL_SCALE, Math.min(Math.round(sample * FULL_SCALE), FULL_SCALE - 1));
    frame.setInt16(index * Int16Array.BYTES_PER_ELEMENT, whole, true);
  });
  return frame.buffer;
}

const recorderSwitchedOff = (was: RecorderAt<"recording">): StepTo<RecorderAt<"ready">> =>
  goes(was, { kind: "ready" }, []);

export function recorderTapped(was: RecorderPart, sessionAddress: string): StepTo<RecorderPart> {
  switch (was.kind) {
    case "waiting":
    case "reading":
      throw new Error("The person switched a mic that they haven't turned on");
    case "ready":
    case "not_allowed":
    case "off_but_wanted":
      return recorderAsked(was, sessionAddress);
    case "record_starting":
      return stays(was, []);
    case "recording":
      return recorderSwitchedOff(was);
  }
}

export const recorderNotAllowed = (was: RecorderAt<"record_starting">): StepTo<RecorderAt<"not_allowed">> =>
  goes(was, { kind: "not_allowed" }, []);

export const recorderLost = (was: RecorderAt<"record_starting" | "recording">): StepTo<RecorderAt<"off_but_wanted">> =>
  goes(was, { kind: "off_but_wanted" }, []);

export function recorderOnceLost(was: RecorderPart): StepTo<RecorderPart> {
  switch (was.kind) {
    case "record_starting":
    case "recording":
      return recorderLost(was);
    case "waiting":
    case "reading":
    case "ready":
    case "not_allowed":
    case "off_but_wanted":
      return stays(was, []);
  }
}

export function isUnasked({ kind }: RecorderPart): boolean {
  switch (kind) {
    case "waiting":
      return true;
    case "reading":
    case "ready":
    case "record_starting":
    case "not_allowed":
    case "off_but_wanted":
    case "recording":
      return false;
  }
}

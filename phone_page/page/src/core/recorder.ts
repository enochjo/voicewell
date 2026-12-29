import type { TappedToRecord } from "../wire/session_messages";
import { connectionAddress, type Effect } from "./effect";
import { type Beginning, type Into, machine, type StateOf, type StepTo, stays } from "./machine";

export type WhyOff = "not_allowed" | "failed" | "stopped";

type RecorderStands =
  | { readonly kind: "waiting" }
  | { readonly kind: "reading" }
  | { readonly kind: "ready" }
  | { readonly kind: "record_starting" }
  | { readonly kind: "off_but_wanted"; readonly why: WhyOff }
  | { readonly kind: "recording" };

interface RecorderLeadsTo {
  readonly waiting: "reading" | "record_starting";
  readonly reading: "record_starting";
  readonly ready: "record_starting";
  readonly record_starting: "recording" | "off_but_wanted";
  readonly off_but_wanted: "record_starting";
  readonly recording: "ready" | "off_but_wanted";
}

export type RecorderPart = StateOf<RecorderStands>;

export type RecorderAt<Kind extends RecorderPart["kind"]> = Extract<RecorderPart, { readonly kind: Kind }>;

type LeadsRecorderTo<Kind extends RecorderPart["kind"]> = RecorderAt<Into<RecorderLeadsTo, Kind>>;

const lettingGo: Effect = { kind: "let_go", connection: "audio" };

const { begins, goes } = machine<RecorderStands, RecorderLeadsTo, "waiting">({
  waiting: [],
  reading: [],
  ready: [],
  record_starting: [lettingGo],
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
    case "off_but_wanted":
      return false;
  }
}

export const recorderWaiting: Beginning<RecorderAt<"waiting">> = begins({ kind: "waiting" }, []);

export const recorderExplained = (was: LeadsRecorderTo<"reading">): StepTo<RecorderAt<"reading">> =>
  goes(was, { kind: "reading" }, []);

const rawMic: MediaTrackConstraints = { echoCancellation: false, noiseSuppression: false, autoGainControl: false };

export const recorderAsked = (
  was: LeadsRecorderTo<"record_starting">,
  sessionAddress: string,
): StepTo<RecorderAt<"record_starting">> =>
  goes(was, { kind: "record_starting" }, [
    { kind: "record", connection: "audio", mic: rawMic, address: connectionAddress("audio", sessionAddress) },
  ]);

type RecorderTells = Pick<TappedToRecord, "audio_key" | "rate" | "at">;

export const recorderStarted = (
  was: LeadsRecorderTo<"recording">,
  told: RecorderTells,
): StepTo<RecorderAt<"recording">> =>
  goes(was, { kind: "recording" }, [
    { kind: "tell_session", connection: "audio", message: { kind: "tapped_to_record", ...told } },
  ]);

export const recorderSwitchedOff = (was: LeadsRecorderTo<"ready">): StepTo<RecorderAt<"ready">> =>
  goes(was, { kind: "ready" }, []);

export const recorderFailed = (
  was: LeadsRecorderTo<"off_but_wanted">,
  why: WhyOff,
): StepTo<RecorderAt<"off_but_wanted">> => goes(was, { kind: "off_but_wanted", why }, []);

export function recorderOnceLost(was: RecorderPart): StepTo<RecorderPart> {
  switch (was.kind) {
    case "record_starting":
    case "recording":
      return recorderFailed(was, "stopped");
    case "waiting":
    case "reading":
    case "ready":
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
    case "off_but_wanted":
    case "recording":
      return false;
  }
}

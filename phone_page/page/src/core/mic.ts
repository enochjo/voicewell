import type { MicHappening } from "./happening";
import { chosen, speaking } from "./languages";
import { standing } from "./machine";
import { hasJoined, type PlaceOf, rowTapped } from "./place";
import {
  type RecorderPart,
  recorderAsked,
  recorderExplained,
  recorderFailed,
  recorderStarted,
  recorderSwitchedOff,
  recorderWaiting,
} from "./recorder";
import { connectionAddress, type Handlers, onlyHappensAt, type StepTo } from "./step";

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

export function whereSoundGoes(hosting: boolean): string {
  const everyone =
    "What your mic hears goes to a rented computer, which writes down who says what. " +
    "The words go to Anthropic to be written as captions.";
  return hosting ? `${everyone} Tell anyone here without a phone.` : everyone;
}

export const micHandlers: Handlers<MicHappening> = {
  recorder_started: onlyHappensAt({
    in_session: (place, { rate, at }) => ({
      to: { ...place, recorder: recorderStarted(standing(place.recorder, "record_starting")) },
      effects: [
        {
          kind: "tell_session",
          connection: "audio",
          message: { kind: "tapped_to_record", audio_key: place.audioKey, rate, at },
        },
      ],
    }),
  }),
  recorder_failed: onlyHappensAt({
    in_session: (place, { why }) => ({
      to: { ...place, recorder: recorderFailed(standing(place.recorder, "record_starting"), why) },
      effects: [],
    }),
  }),
  recorder_stopped: onlyHappensAt({
    in_session: (place) => ({
      to: { ...place, recorder: recorderFailed(standing(place.recorder, "recording"), "stopped") },
      effects: [{ kind: "let_go", connection: "audio" }],
    }),
  }),
  mic_heard: onlyHappensAt({
    in_session: (place, { samples }) => {
      standing(place.recorder, "recording");
      return { to: place, effects: [{ kind: "send_audio", connection: "audio", frame: audioFrame(samples) }] };
    },
  }),
  mic_tapped: onlyHappensAt({
    in_session: (place) => {
      const { recorder } = place;
      switch (recorder.kind) {
        case "waiting":
          throw new Error("The person tapped Mic before joining");
        case "reading":
          return { to: { ...place, menu: rowTapped(place.menu, "mic") }, effects: [] };
        case "ready":
        case "off_but_wanted":
          return recordingFrom(place, recorder);
        case "record_starting":
          return { to: place, effects: [] };
        case "recording":
          return {
            to: { ...place, recorder: recorderSwitchedOff(recorder) },
            effects: [{ kind: "let_go", connection: "audio" }],
          };
      }
    },
  }),
  turn_on_mic_tapped: onlyHappensAt({
    in_session: (place) =>
      recordingFrom({ ...place, menu: { ...place.menu, row: null } }, standing(place.recorder, "reading")),
  }),
};

export function joined(
  place: PlaceOf<"in_session">,
  { mic }: { readonly mic: boolean },
): StepTo<PlaceOf<"in_session">> {
  const waiting = standing(place.recorder, "waiting");
  const telling = hasJoined(place) ? [] : [speaking(chosen(place.speaks))];
  const step = mic
    ? recordingFrom(place, waiting)
    : { to: { ...place, recorder: recorderExplained(waiting) }, effects: [] };
  return { to: step.to, effects: [...telling, ...step.effects] };
}

export const recorderOnArrival = ({ lost }: PlaceOf<"joining">): RecorderPart => lost ?? recorderWaiting;

export function recorderOnceLost(place: PlaceOf<"joining" | "in_session">): RecorderPart {
  const recorder = place.kind === "joining" ? recorderOnArrival(place) : place.recorder;
  switch (recorder.kind) {
    case "record_starting":
    case "recording":
      return recorderFailed(recorder, "stopped");
    case "waiting":
    case "reading":
    case "ready":
    case "off_but_wanted":
      return recorder;
  }
}

function recordingFrom(
  place: PlaceOf<"in_session">,
  recorder: Parameters<typeof recorderAsked>[0],
): StepTo<PlaceOf<"in_session">> {
  return {
    to: { ...place, recorder: recorderAsked(recorder) },
    effects: [
      {
        kind: "record",
        connection: "audio",
        mic: rawMic,
        address: connectionAddress("audio", place.address),
      },
    ],
  };
}

const rawMic: MediaTrackConstraints = { echoCancellation: false, noiseSuppression: false, autoGainControl: false };

const FULL_SCALE = 32_768;

function audioFrame(samples: Float32Array): ArrayBuffer {
  const frame = new DataView(new ArrayBuffer(samples.length * Int16Array.BYTES_PER_ELEMENT));
  samples.forEach((sample, index) => {
    const whole = Math.max(-FULL_SCALE, Math.min(Math.round(sample * FULL_SCALE), FULL_SCALE - 1));
    frame.setInt16(index * Int16Array.BYTES_PER_ELEMENT, whole, true);
  });
  return frame.buffer;
}

import type { MicHappening } from "./happening";
import { chosen } from "./languages";
import { changes, type StepTo, standing, stays } from "./machine";
import { hasJoined, type PlaceOf, speaking } from "./place";
import {
  type RecorderPart,
  recorderAsked,
  recorderExplained,
  recorderFailed,
  recorderStarted,
  recorderSwitchedOff,
} from "./recorder";
import { type Handlers, onlyHappensAt } from "./step";

export const TURN_ON_MIC_SHOWN = "Turn on mic";

export function whereSoundGoes(hosting: boolean): string {
  const everyone =
    "What your mic hears goes to a rented computer, which writes down who says what. " +
    "The words go to Anthropic to be written as captions.";
  return hosting ? `${everyone} Tell anyone here without a phone.` : everyone;
}

const recorderNow = (place: PlaceOf<"in_session">, recorder: StepTo<RecorderPart>) => changes(place, { recorder }, []);

export const micHandlers: Handlers<MicHappening> = {
  recorder_started: onlyHappensAt({
    in_session: (place, { rate, at }) => {
      const told = { audio_key: place.audioKey, rate, at };
      return recorderNow(place, recorderStarted(standing(place.recorder, "record_starting"), told));
    },
  }),
  recorder_failed: onlyHappensAt({
    in_session: (place, { why }) =>
      recorderNow(place, recorderFailed(standing(place.recorder, "record_starting"), why)),
  }),
  recorder_stopped: onlyHappensAt({
    in_session: (place) => recorderNow(place, recorderFailed(standing(place.recorder, "recording"), "stopped")),
  }),
  mic_heard: onlyHappensAt({
    in_session: (place, { samples }) => {
      standing(place.recorder, "recording");
      return stays(place, [{ kind: "send_audio", connection: "audio", frame: audioFrame(samples) }]);
    },
  }),
  mic_tapped: onlyHappensAt({
    in_session: (place) => {
      const { recorder } = place;
      switch (recorder.kind) {
        case "waiting":
        case "reading":
          throw new Error("The person switched a mic that they haven't turned on");
        case "ready":
        case "off_but_wanted":
          return recorderNow(place, recorderAsked(recorder, place.address));
        case "record_starting":
          return stays(place, []);
        case "recording":
          return recorderNow(place, recorderSwitchedOff(recorder));
      }
    },
  }),
  turn_on_mic_tapped: onlyHappensAt({
    in_session: (place) => {
      const recorder = recorderAsked(standing(place.recorder, "reading"), place.address);
      return changes(place, { recorder, menu: { ...place.menu, row: null } }, []);
    },
  }),
};

export function joined(
  place: PlaceOf<"in_session">,
  { mic }: { readonly mic: boolean },
): StepTo<PlaceOf<"in_session">> {
  const waiting = standing(place.recorder, "waiting");
  const recorder = mic ? recorderAsked(waiting, place.address) : recorderExplained(waiting);
  const telling = hasJoined(place) ? [] : [speaking(chosen(place.speaks))];
  return changes(place, { invited: null, recorder }, telling);
}

const FULL_SCALE = 32_768;

function audioFrame(samples: Float32Array): ArrayBuffer {
  const frame = new DataView(new ArrayBuffer(samples.length * Int16Array.BYTES_PER_ELEMENT));
  samples.forEach((sample, index) => {
    const whole = Math.max(-FULL_SCALE, Math.min(Math.round(sample * FULL_SCALE), FULL_SCALE - 1));
    frame.setInt16(index * Int16Array.BYTES_PER_ELEMENT, whole, true);
  });
  return frame.buffer;
}

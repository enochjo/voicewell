// The mic of a Phone in its session: turned on and off, and what it hears sent on.
import {
  answerTimingCheck,
  audioFrame,
  heard,
  readToRecorder,
  type ToRecorder,
  tapToRecord,
} from "../world/phone_link";
import { chosen, speaking } from "./languages";
import { hasJoined, type Place, type PlaceOf, type RecorderPart } from "./place";
import { assertShowing, type Handlers, type Step, unchanged } from "./step";

/** Something that happened to the mic. */
export type MicHappening =
  // The person tapped Join session once it was ready, or Turn on mic, to record.
  | { readonly kind: "record_tapped" }
  // The mic and the audio connection opened, recording at `rate` samples a second from when the page's own clock read
  // `at`, in seconds.
  | { readonly kind: "recorder_started"; readonly rate: number; readonly at: number }
  // `text` arrived on the page's audio connection when its own clock read `at`.
  | { readonly kind: "recorder_message_arrived"; readonly text: string; readonly at: number }
  // The mic or the audio connection couldn't be opened, such as when the person refused the mic.
  | { readonly kind: "recorder_failed" }
  // The mic heard `samples`, the next stretch since the last: one channel, each from -1 to 1 of its full scale.
  | { readonly kind: "mic_heard"; readonly samples: Float32Array }
  // The person tapped Mic, to record, or to stop.
  | { readonly kind: "mic_tapped" };

/** What the page does on each. */
export const micHandlers: Handlers<MicHappening> = {
  record_tapped: (place) => {
    assertShowing(place, "in_session");
    if (!["waiting", "ready", "off_but_wanted"].includes(place.recorder.kind)) {
      throw new Error(`The person tapped to record while the recorder was ${place.recorder.kind}`);
    }
    return hasJoined(place) ? startRecording(place) : joinedRecording(place);
  },
  recorder_started: (place, { rate, at }) => {
    assertRecorder(place, "record_starting");
    const { recorder, message } = tapToRecord(rate, at);
    return {
      place: { ...place, recorder: { kind: "recording", recorder } },
      effects: [{ kind: "tell_session", connection: "audio", message }],
    };
  },
  recorder_message_arrived: (place, { text, at }) => {
    const message = readToRecorder(text);
    if (message === undefined) {
      return unchanged(place);
    }
    assertRecorder(place, "recording");
    return afterRecorderTold(place, message, at);
  },
  recorder_failed: (place) => {
    assertRecorder(place, "record_starting");
    return { place: { ...place, recorder: { kind: "off_but_wanted" } }, effects: [] };
  },
  mic_heard: (place, { samples }) => {
    assertRecorder(place, "recording");
    const { recorder, firstSample } = heard(place.recorder.recorder, samples.length);
    return {
      place: { ...place, recorder: { kind: "recording", recorder } },
      effects: [{ kind: "send_audio", connection: "audio", frame: audioFrame(firstSample, samples) }],
    };
  },
  mic_tapped: (place) => {
    assertShowing(place, "in_session");
    return afterMic(place);
  },
};

// Mic was tapped on `place`. A tap while the mic is still opening for an earlier one waits for it.
function afterMic(place: PlaceOf<"in_session">): Step {
  switch (place.recorder.kind) {
    // The Menu, which holds Mic, comes with joining.
    case "waiting":
      throw new Error("The person tapped Mic before joining the session");
    case "ready":
    case "off_but_wanted":
      return startRecording(place);
    case "record_starting":
      return unchanged(place);
    case "recording":
      return {
        place: { ...place, recorder: { kind: "ready" } },
        effects: [{ kind: "let_go", connection: "audio" }],
      };
  }
}

/** A Guest's page on `place` joins its session, telling it the language its person chose, and starts the mic. */
export function joinedRecording(place: PlaceOf<"in_session">): Step {
  const recording = startRecording(place);
  return { place: recording.place, effects: [speaking(chosen(place.speaks)), ...recording.effects] };
}

function startRecording(place: PlaceOf<"in_session">): Step {
  return {
    place: { ...place, recorder: { kind: "record_starting" } },
    effects: [{ kind: "record", connection: "audio", mic: rawMic, address: place.audioAddress }],
  };
}

// The mic with the browser's own clean-up switched off, and no rate asked, so it records at the phone's own.
const rawMic: MediaTrackConstraints = { echoCancellation: false, noiseSuppression: false, autoGainControl: false };

function afterRecorderTold(place: Place, message: ToRecorder, at: number): Step {
  switch (message.kind) {
    // Answered at once, so the round trip measures the network rather than the page.
    case "timing_check":
      return {
        place,
        effects: [{ kind: "tell_session", connection: "audio", message: answerTimingCheck(message, at) }],
      };
  }
}

// A happening for a recorder that is `kind` is a bug at any other time.
function assertRecorder<Kind extends RecorderPart["kind"]>(
  place: Place,
  kind: Kind,
): asserts place is PlaceOf<"in_session"> & {
  readonly recorder: Extract<RecorderPart, { readonly kind: Kind }>;
} {
  assertShowing(place, "in_session");
  if (place.recorder.kind !== kind) {
    throw new Error(`The page got a happening for ${kind} while its recorder was ${place.recorder.kind}`);
  }
}

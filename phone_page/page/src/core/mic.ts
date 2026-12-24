// The mic of a Phone in its session: turned on and off, and what it hears sent on.
import { read } from "../world/read";
import { type ToRecorder, toRecorder } from "../world/session_messages";
import { ANSWERED_WITHIN } from "./front_desk";
import { chosen, speaking } from "./languages";
import { hasJoined, type Place, type PlaceOf } from "./place";
import { assertShowing, connectionAddress, type Handlers, type Step, unchanged } from "./step";

/** The recorder's part of the page in a session. */
export type RecorderPart =
  // Its person has yet to tap Join session, which starts the mic: iPhone lets a page use the mic only after a tap.
  | { readonly kind: "waiting" }
  // The mic is off.
  | { readonly kind: "ready" }
  // The person tapped to record, and the mic and the audio connection are opening.
  | { readonly kind: "record_starting" }
  // The mic is off though its person turned it on: it couldn't be opened, or the phone stopped it, or the connection dropped.
  | { readonly kind: "off_but_wanted" }
  | { readonly kind: "recording" };

/** Whether the person has the mic on, or coming on. */
export function micWanted({ kind }: RecorderPart): boolean {
  return kind === "record_starting" || kind === "recording";
}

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
  // The phone stopped the mic while it recorded, as for a call or as it locks. A muted one goes on, hearing silence.
  | { readonly kind: "recorder_stopped" }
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
    return {
      place: { ...place, recorder: { kind: "recording" } },
      effects: [
        {
          kind: "tell_session",
          connection: "audio",
          message: { kind: "tapped_to_record", audio_key: place.audioKey, rate, at, name: null },
        },
      ],
    };
  },
  recorder_message_arrived: (place, { text, at }) => {
    const message = read(text, toRecorder);
    if (message === null) {
      return unchanged(place);
    }
    assertRecorder(place, "recording");
    return afterRecorderTold(place, message, at);
  },
  recorder_failed: (place) => {
    assertRecorder(place, "record_starting");
    return { place: { ...place, recorder: { kind: "off_but_wanted" } }, effects: [] };
  },
  // Its Recording ends with its connection, so the words after the stop aren't placed too early; a tap begins another.
  recorder_stopped: (place) => {
    assertRecorder(place, "recording");
    return {
      place: { ...place, recorder: { kind: "off_but_wanted" } },
      effects: [{ kind: "let_go", connection: "audio" }],
    };
  },
  mic_heard: (place, { samples }) => {
    assertRecorder(place, "recording");
    return { place, effects: [{ kind: "send_audio", connection: "audio", frame: audioFrame(samples) }] };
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
    effects: [
      {
        kind: "record",
        connection: "audio",
        within: ANSWERED_WITHIN,
        mic: rawMic,
        address: connectionAddress("audio", place.address),
      },
    ],
  };
}

// The mic with the browser's own clean-up switched off, and no rate asked, so it records at the phone's own.
const rawMic: MediaTrackConstraints = { echoCancellation: false, noiseSuppression: false, autoGainControl: false };

// The most a sample may be, sent as a signed 16-bit whole number.
const FULL_SCALE = 32_768;

// `samples`, each from -1 to 1 of the mic's full scale, as the session takes them: signed 16-bit whole numbers, least byte
// first. One past full scale is sent as the loudest a sample can be, never wrapped round.
function audioFrame(samples: Float32Array): ArrayBuffer {
  const frame = new DataView(new ArrayBuffer(samples.length * Int16Array.BYTES_PER_ELEMENT));
  samples.forEach((sample, index) => {
    const whole = Math.max(-FULL_SCALE, Math.min(Math.round(sample * FULL_SCALE), FULL_SCALE - 1));
    frame.setInt16(index * Int16Array.BYTES_PER_ELEMENT, whole, true);
  });
  return frame.buffer;
}

function afterRecorderTold(place: Place, message: ToRecorder, at: number): Step {
  switch (message.kind) {
    // Answered at once, so the round trip measures the network rather than the page.
    case "timing_check":
      return {
        place,
        effects: [
          {
            kind: "tell_session",
            connection: "audio",
            message: { kind: "timing_check_answered", number: message.number, at },
          },
        ],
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

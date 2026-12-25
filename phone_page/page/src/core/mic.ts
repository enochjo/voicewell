import { read } from "../world/read";
import { toRecorder } from "../world/session_messages";
import type { MicHappening } from "./happening";
import { chosen, speaking } from "./languages";
import { hasJoined, type Place, type PlaceOf, type RecorderPart, rowTapped } from "./place";
import { assertShowing, connectionAddress, type Handlers, type Step, unchanged } from "./step";

export function micWanted({ kind }: RecorderPart): boolean {
  return kind === "record_starting" || kind === "recording";
}

export function whereSoundGoes(hosting: boolean): string {
  const everyone =
    "What your mic hears goes to a rented computer, which writes down who says what. " +
    "The words go to Anthropic to be translated.";
  return hosting ? `${everyone} Tell anyone here without a phone.` : everyone;
}

export const micHandlers: Handlers<MicHappening> = {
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
    const check = read(text, toRecorder);
    if (check === null) {
      return unchanged(place);
    }
    assertRecorder(place, "recording");
    const message = { kind: "timing_check_answered", number: check.number, at } as const;
    return { place, effects: [{ kind: "tell_session", connection: "audio", message }] };
  },
  recorder_failed: (place, { why }) => {
    assertRecorder(place, "record_starting");
    return { place: { ...place, recorder: { kind: "off_but_wanted", why } }, effects: [] };
  },
  recorder_stopped: (place) => {
    assertRecorder(place, "recording");
    return {
      place: { ...place, recorder: { kind: "off_but_wanted", why: "stopped" } },
      effects: [{ kind: "let_go", connection: "audio" }],
    };
  },
  mic_heard: (place, { samples }) => {
    assertRecorder(place, "recording");
    return { place, effects: [{ kind: "send_audio", connection: "audio", frame: audioFrame(samples) }] };
  },
  mic_tapped: (place) => {
    assertShowing(place, "in_session");
    switch (place.recorder.kind) {
      case "waiting":
        throw new Error("The person tapped Mic before joining");
      case "reading":
        return { place: { ...place, menu: rowTapped(place.menu, "mic") }, effects: [] };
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
  },
  turn_on_mic_tapped: (place) => {
    assertRecorder(place, "reading");
    return startRecording({ ...place, menu: { ...place.menu, row: null } });
  },
};

export function joined(place: PlaceOf<"in_session">, mic: boolean): Step {
  assertRecorder(place, "waiting");
  const telling = hasJoined(place) ? [] : [speaking(chosen(place.speaks))];
  const step: Step = mic ? startRecording(place) : { place: { ...place, recorder: { kind: "reading" } }, effects: [] };
  return { place: step.place, effects: [...telling, ...step.effects] };
}

function startRecording(place: PlaceOf<"in_session">): Step {
  return {
    place: { ...place, recorder: { kind: "record_starting" } },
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

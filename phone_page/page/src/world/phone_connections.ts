// The Phone's connections to its session: the text one, and the audio one, which has the mic that is heard on it.
/// <reference types="vite/client" />

import { ANSWERED_WITHIN } from "../core/front_desk";
import type { Connection, Effect } from "../core/step";
import type { Happened } from "../core/whole_page";
import { clock } from "./clock";
// Vite's build bundles the worklet into a file of its own and gives its address. Only the build: Vite's dev server
// would add an importScripts call to it, which a worklet doesn't have, so the page is always built (run-on-the-mac).
import recorderWorkletAddress from "./recorder_worklet.ts?worker&url";

type EffectOf<Kind extends Effect["kind"]> = Extract<Effect, { readonly kind: Kind }>;

/** The connections a page has open or opening, one by each name. What comes on one is told as the effect that opened it
 * says, and nothing more comes from one let go of. */
export interface PhoneConnections {
  connect(effect: EffectOf<"connect">): void;
  record(effect: EffectOf<"record">): void;
  /** Sends `data` on `connection`, which must be open. */
  send(connection: Connection, data: string | ArrayBuffer): void;
  letGo(connection: Connection): void;
}

// A connection the page holds.
interface Held {
  // Null while its mic is still opening.
  readonly socket: WebSocket | null;
  readonly close: () => void;
}

/** The connections of a page told what comes by `happened`, none open yet. */
export function phoneConnections(happened: Happened): PhoneConnections {
  const held = new Map<Connection, Held>();
  const { now, after } = clock;

  function hold(connection: Connection, its: Held): void {
    held.set(connection, its);
    // A close always follows an error too.
    its.socket?.addEventListener(
      "close",
      whileHeld(connection, its, () => happened({ kind: "connection_closed", connection })),
    );
  }

  // `then`, doing nothing once the page no longer holds `its` as `connection`.
  function whileHeld<Given>(connection: Connection, its: Held, then: (given: Given) => void): (given: Given) => void {
    return (given) => {
      if (held.get(connection) === its) {
        then(given);
      }
    };
  }

  return {
    connect: ({ connection, address, first }) => {
      const socket = new WebSocket(address);
      // Closed while still opening, a connection comes back as closed.
      const stopWaiting = after(ANSWERED_WITHIN, () => socket.close());
      socket.addEventListener("open", () => {
        stopWaiting();
        socket.send(JSON.stringify(first));
      });
      const its = {
        socket,
        close: () => {
          stopWaiting();
          socket.close();
        },
      };
      hold(connection, its);
      socket.addEventListener(
        "message",
        whileHeld(connection, its, ({ data }: MessageEvent<string>) =>
          happened({ kind: "message_arrived", text: data }),
        ),
      );
    },
    record: (effect) => {
      const { connection } = effect;
      const lettingGo = new AbortController();
      const close = () => lettingGo.abort();
      const opening: Held = { socket: null, close };
      hold(connection, opening);
      void openRecorder(effect, lettingGo).then(
        whileHeld(connection, opening, (open) => {
          const its = { socket: open.socket, close };
          hold(connection, its);
          happened({ kind: "recorder_started", rate: open.audio.sampleRate, at: now() });
          open.socket.addEventListener(
            "message",
            whileHeld(connection, its, ({ data }: MessageEvent<string>) =>
              happened({ kind: "recorder_message_arrived", text: data, at: now() }),
            ),
          );
          heardWith(
            open,
            whileHeld(connection, its, (samples) => happened({ kind: "mic_heard", samples })),
          );
          void stoppedByPhone(open).then(whileHeld(connection, its, () => happened({ kind: "recorder_stopped" })));
        }),
        whileHeld(connection, opening, () => {
          held.delete(connection);
          happened({ kind: "recorder_failed" });
        }),
      );
    },
    send: (connection, data) => {
      const socket = held.get(connection)?.socket;
      if (!socket) {
        throw new Error(`The page sent on its ${connection} connection, which it doesn't hold open`);
      }
      socket.send(data);
    },
    letGo: (connection) => {
      held.get(connection)?.close();
      held.delete(connection);
    },
  };
}

interface OpenRecorder {
  readonly mic: MediaStream;
  readonly audio: AudioContext;
  readonly recorder: AudioWorkletNode;
  readonly socket: WebSocket;
}

// Calls `then` with each stretch the mic of an open recorder hears from now on.
function heardWith({ mic, audio, recorder }: OpenRecorder, then: (samples: Float32Array) => void): void {
  recorder.port.addEventListener("message", ({ data }: MessageEvent<Float32Array>) => then(data));
  recorder.port.start();
  audio.createMediaStreamSource(mic).connect(recorder);
  // The recorder writes no sound, so joining it to the speaker plays nothing; it only keeps the browser running it.
  recorder.connect(audio.destination);
}

// Resolves once the phone has stopped the mic of an open recorder: its audio no longer runs, as during a phone call, or
// its track has ended. A muted mic does neither, and hears silence.
function stoppedByPhone({ mic, audio }: OpenRecorder): Promise<void> {
  return new Promise((stops) => {
    const tracks = mic.getAudioTracks();
    const looked = () => {
      if (audio.state !== "running" || tracks.some(({ readyState }) => readyState === "ended")) {
        stops();
      }
    };
    audio.addEventListener("statechange", looked);
    for (const track of tracks) {
      track.addEventListener("ended", looked);
    }
    // It may have stopped while its connection opened.
    looked();
  });
}

function stopped(mic: MediaStream): void {
  for (const track of mic.getTracks()) {
    track.stop();
  }
}

// How long the page's audio may take to start running, in seconds, before the phone is taken to want a tap first, as
// it never says so. Guessed.
const AUDIO_STARTS_WITHIN = 2;

// The mic, asked for as `ask` says, its audio running, and the audio connection at `address`, open. All of it, open or
// opening, is let go of as `lettingGo` aborts, which it does if any can't be opened, or not in time once it has the mic.
async function openRecorder(
  { mic: ask, address }: EffectOf<"record">,
  lettingGo: AbortController,
): Promise<OpenRecorder> {
  const { signal } = lettingGo;
  // Its person may take any time to allow it.
  const mic = await navigator.mediaDevices.getUserMedia({ audio: ask });
  if (signal.aborted) {
    stopped(mic);
    throw signal.reason;
  }
  let audio: AudioContext | null = null;
  let socket: WebSocket | null = null;
  signal.addEventListener("abort", () => {
    stopped(mic);
    void audio?.close();
    socket?.close();
  });
  const unlessLetGo = <Opened>(opening: Promise<Opened>) =>
    new Promise<Opened>((opened, failed) => {
      opening.then(opened, failed);
      signal.addEventListener("abort", failed);
    });
  const stopWaiting = clock.after(ANSWERED_WITHIN, () => lettingGo.abort());
  try {
    const micRate = mic.getAudioTracks()[0]?.getSettings().sampleRate;
    // Run the page's audio at the mic's own rate, so the browser converts nothing. Firefox doesn't say its
    // mic's rate, so it records at its audio's own.
    audio = micRate === undefined ? new AudioContext() : new AudioContext({ sampleRate: micRate });
    const running = audio.resume();
    await unlessLetGo(audio.audioWorklet.addModule(recorderWorkletAddress));
    const recorder = new AudioWorkletNode(audio, "phone-recorder");
    await unlessLetGo(
      new Promise<void>((started, failed) => {
        running.then(started, failed);
        clock.after(AUDIO_STARTS_WITHIN, () => failed(new Error("The phone didn't start the page's audio")));
      }),
    );
    const connecting = new WebSocket(address);
    socket = connecting;
    await unlessLetGo(
      new Promise((opened, failed) => {
        connecting.addEventListener("open", opened);
        connecting.addEventListener("error", failed);
      }),
    );
    return { mic, audio, recorder, socket };
  } catch (failure) {
    lettingGo.abort();
    throw failure;
  } finally {
    stopWaiting();
  }
}

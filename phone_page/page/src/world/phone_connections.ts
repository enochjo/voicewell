import type { Effect } from "../core/effect";
import { ANSWERED_WITHIN_SECONDS } from "../core/front_desk";
import type { Connection, Hears } from "../core/happening";
import { clock } from "./clock";
import { RECORDER_NAME } from "./recorder_name";
import recorderWorkletAddress from "./recorder_worklet.ts?worker&url";
import { unlessRefused } from "./refused";

type EffectOf<Kind extends Effect["kind"]> = Extract<Effect, { readonly kind: Kind }>;

export interface PhoneConnections {
  readonly connect: (effect: EffectOf<"connect">) => void;
  readonly record: (effect: EffectOf<"record">) => void;
  readonly send: (connection: Connection, data: string | ArrayBuffer) => void;
  readonly letGo: (connection: Connection) => void;
}

interface Held {
  readonly socket: WebSocket | null;
  readonly close: () => void;
}

interface HeldConnections extends Pick<PhoneConnections, "send" | "letGo"> {
  readonly hold: (connection: Connection, its: Held) => void;
  readonly whileHeld: <Given>(
    connection: Connection,
    its: Held,
    then: (given: Given) => void,
  ) => (given: Given) => void;
}

function heldConnections(happened: Hears): HeldConnections {
  const held: Record<Connection, Held | null> = { text: null, audio: null };

  function hold(connection: Connection, its: Held): void {
    held[connection] = its;
    its.socket?.addEventListener(
      "close",
      whileHeld(connection, its, () => happened({ kind: "connection_closed" })),
    );
  }

  function whileHeld<Given>(connection: Connection, its: Held, then: (given: Given) => void): (given: Given) => void {
    return (given) => {
      if (held[connection] === its) {
        then(given);
      }
    };
  }

  return {
    hold,
    whileHeld,
    send: (connection, data) => {
      const socket = held[connection]?.socket;
      if (!socket) {
        throw new Error(`The page sent on its ${connection} connection, which it doesn't hold open`);
      }
      socket.send(data);
    },
    letGo: (connection) => {
      held[connection]?.close();
      held[connection] = null;
    },
  };
}

export function phoneConnections(happened: Hears): PhoneConnections {
  const { hold, whileHeld, send, letGo } = heldConnections(happened);
  const { now, after } = clock;
  return {
    connect: ({ connection, address, first }) => {
      const socket = new WebSocket(address);
      const stopWaiting = after(ANSWERED_WITHIN_SECONDS, () => socket.close());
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
        whileHeld(connection, its, ({ data }: MessageEvent<unknown>) => {
          if (typeof data === "string") {
            happened({ kind: "message_arrived", text: data });
          }
        }),
      );
    },
    record: (effect) => {
      const { connection } = effect;
      const lettingGo = new AbortController();
      const close = () => lettingGo.abort();
      const opening: Held = { socket: null, close };
      hold(connection, opening);
      openRecorder(effect, lettingGo).then(
        whileHeld(connection, opening, (open) => {
          const its = { socket: open.socket, close };
          hold(connection, its);
          happened({ kind: "recorder_started", rate: open.audio.sampleRate, at: now() });
          heardWith(
            open,
            whileHeld(connection, its, (samples) => happened({ kind: "mic_heard", samples })),
          );
          onceStoppedByPhone(
            open,
            whileHeld<void>(connection, its, () => happened({ kind: "recorder_stopped" })),
          );
        }),
        whileHeld(connection, opening, (failure: unknown) => {
          letGo(connection);
          happened({ kind: "recorder_failed", why: failure instanceof MicNotAllowed ? "not_allowed" : "failed" });
          if (!(failure instanceof RecorderFailed)) {
            unlessRefused(failure);
          }
        }),
      );
    },
    send,
    letGo,
  };
}

interface OpenRecorder {
  readonly mic: MediaStream;
  readonly audio: AudioContext;
  readonly recorder: AudioWorkletNode;
  readonly socket: WebSocket;
}

function heardWith({ mic, audio, recorder }: OpenRecorder, then: (samples: Float32Array) => void): void {
  recorder.port.addEventListener("message", ({ data }: MessageEvent<unknown>) => {
    if (data instanceof Float32Array) {
      then(data);
    }
  });
  recorder.port.start();
  audio.createMediaStreamSource(mic).connect(recorder);
  recorder.connect(audio.destination);
}

function onceStoppedByPhone({ mic, audio }: OpenRecorder, then: () => void): void {
  const tracks = mic.getAudioTracks();
  let isStopped = false;
  const looked = () => {
    if (!isStopped && (audio.state !== "running" || tracks.some(({ readyState }) => readyState === "ended"))) {
      isStopped = true;
      then();
    }
  };
  audio.addEventListener("statechange", looked);
  for (const track of tracks) {
    track.addEventListener("ended", looked);
  }
  looked();
}

function stopped(mic: MediaStream): void {
  for (const track of mic.getTracks()) {
    track.stop();
  }
}

class RecorderFailed extends Error {}

class MicNotAllowed extends RecorderFailed {}

function micOpened(ask: MediaTrackConstraints): Promise<MediaStream> {
  return navigator.mediaDevices.getUserMedia({ audio: ask }).catch((refused: unknown) => {
    throw refused instanceof DOMException && refused.name === "NotAllowedError" ? new MicNotAllowed() : refused;
  });
}

const AUDIO_STARTS_WITHIN_SECONDS = 2;

async function openRecorder(
  { mic: ask, address }: EffectOf<"record">,
  lettingGo: AbortController,
): Promise<OpenRecorder> {
  const { signal } = lettingGo;
  const mic = await micOpened(ask);
  if (signal.aborted) {
    stopped(mic);
    signal.throwIfAborted();
  }
  let audio: AudioContext | null = null;
  let socket: WebSocket | null = null;
  signal.addEventListener("abort", () => {
    stopped(mic);
    audio?.close().catch(unlessRefused);
    socket?.close();
  });
  const unlessLetGo = <Opened>(opening: Promise<Opened>) =>
    new Promise<Opened>((opened, failed) => {
      opening.then(opened, failed);
      signal.addEventListener("abort", () => failed(new RecorderFailed("The recorder was let go of")));
    });
  const stopWaiting = clock.after(ANSWERED_WITHIN_SECONDS, () => lettingGo.abort());
  try {
    const micRate = mic.getAudioTracks()[0]?.getSettings().sampleRate;
    audio = micRate === undefined ? new AudioContext() : new AudioContext({ sampleRate: micRate });
    const running = audio.resume();
    await unlessLetGo(audio.audioWorklet.addModule(recorderWorkletAddress));
    const recorder = new AudioWorkletNode(audio, RECORDER_NAME);
    await unlessLetGo(
      new Promise<void>((started, failed) => {
        running.then(started, failed);
        clock.after(AUDIO_STARTS_WITHIN_SECONDS, () =>
          failed(new RecorderFailed("The phone didn't start the page's audio")),
        );
      }),
    );
    const connecting = new WebSocket(address);
    socket = connecting;
    await unlessLetGo(
      new Promise((opened, failed) => {
        connecting.addEventListener("open", opened);
        connecting.addEventListener("error", () => failed(new RecorderFailed("The session wasn't reached")));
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

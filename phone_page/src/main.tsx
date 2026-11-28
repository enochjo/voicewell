// The Phone page's thin runner: it does what the pure piece decides and draws the screen it gives, deciding nothing
// itself (CODING_STANDARDS.md, functional core, imperative shell).
import { createRoot } from "react-dom/client";
import { audioFrame, startSession } from "./phone_link";
import { type Effect, type Happening, next, opened, type Screen, type Step } from "./pure_piece";

const root = createRoot(document.getElementById("page") as HTMLElement);
let screen: Screen;
let audioConnection: WebSocket;

function happen(happening: Happening): void {
  take(next(screen, happening));
}

function take(step: Step): void {
  screen = step.screen;
  root.render(<Page screen={screen} />);
  for (const effect of step.effects) {
    perform(effect);
  }
}

function perform(effect: Effect): void {
  switch (effect.kind) {
    case "start_session":
      void fetch(startSession.path, { method: startSession.method })
        .then((response) => response.json())
        .then(
          (answer: unknown) => happen({ kind: "front_desk_answered", answer }),
          () => happen({ kind: "front_desk_unreached" }),
        );
      return;
    case "connect": {
      const connection = new WebSocket(effect.address);
      connection.addEventListener("message", (event: MessageEvent<string>) => {
        happen({ kind: "message_arrived", text: event.data });
      });
      return;
    }
    case "record":
      void openRecorder(effect.mic, effect.address).then(record, () => happen({ kind: "recorder_failed" }));
      return;
    case "tell_session":
      audioConnection.send(JSON.stringify(effect.message));
      return;
    case "send_audio":
      audioConnection.send(audioFrame(effect.firstSample, effect.samples));
      return;
  }
}

// Hands on what the mic hears in stretches of 4096 samples, about a tenth of a second. Any size is heard alike; this
// one only spares the page a redraw for every 128 samples the browser hears at a time.
const recorderWorklet = URL.createObjectURL(
  new Blob(
    [
      `registerProcessor("phone-recorder", class extends AudioWorkletProcessor {
        heard = new Float32Array(4096);
        filled = 0;
        process([[channel]]) {
          for (const sample of channel ?? []) {
            this.heard[this.filled++] = sample;
            if (this.filled === this.heard.length) {
              this.port.postMessage(this.heard);
              this.heard = new Float32Array(this.heard.length);
              this.filled = 0;
            }
          }
          return true;
        }
      });`,
    ],
    { type: "text/javascript" },
  ),
);

interface OpenRecorder {
  readonly mic: MediaStream;
  readonly audio: AudioContext;
  readonly recorder: AudioWorkletNode;
  readonly connection: WebSocket;
}

// The mic, asked for as `micAsk` says, and the audio connection at `address`, both open; if either can't be, the mic
// is let go and this fails.
async function openRecorder(micAsk: MediaTrackConstraints, address: string): Promise<OpenRecorder> {
  const mic = await navigator.mediaDevices.getUserMedia({ audio: micAsk });
  try {
    const micRate = mic.getAudioTracks()[0]?.getSettings().sampleRate;
    // Run the page's audio at the mic's own rate, so the browser converts nothing (ADR 67). Firefox doesn't say its
    // mic's rate, so it records at its audio's own.
    const audio = micRate === undefined ? new AudioContext() : new AudioContext({ sampleRate: micRate });
    await audio.audioWorklet.addModule(recorderWorklet);
    const recorder = new AudioWorkletNode(audio, "phone-recorder");
    const connection = new WebSocket(address);
    await new Promise((opened, failed) => {
      connection.addEventListener("open", opened);
      connection.addEventListener("error", failed);
    });
    return { mic, audio, recorder, connection };
  } catch (failure) {
    for (const track of mic.getTracks()) {
      track.stop();
    }
    throw failure;
  }
}

function record({ mic, audio, recorder, connection }: OpenRecorder): void {
  audioConnection = connection;
  happen({ kind: "recorder_started", rate: audio.sampleRate, at: pageClock() });
  connection.addEventListener("message", (event: MessageEvent<string>) => {
    happen({ kind: "recorder_message_arrived", text: event.data, at: pageClock() });
  });
  recorder.port.addEventListener("message", (event: MessageEvent<Float32Array>) => {
    happen({ kind: "mic_heard", samples: event.data });
  });
  recorder.port.start();
  audio.createMediaStreamSource(mic).connect(recorder);
  // The recorder writes no sound, so joining it to the speaker plays nothing; it only keeps the browser running it.
  recorder.connect(audio.destination);
  void audio.resume();
}

function Page({ screen }: { readonly screen: Screen }) {
  const startButton = (
    <button type="button" onClick={() => happen({ kind: "start_tapped" })}>
      Start a session
    </button>
  );
  switch (screen.kind) {
    case "start":
      return <main>{startButton}</main>;
    case "starting":
    case "joining":
      return (
        <main>
          <p role="status">Starting the session…</p>
        </main>
      );
    case "start_failed":
      return (
        <main>
          <p role="alert">{screen.why}</p>
          {startButton}
        </main>
      );
    case "ready":
      return (
        <main>
          <p role="status">The session is ready.</p>
          <button type="button" onClick={() => happen({ kind: "record_tapped" })}>
            Record
          </button>
        </main>
      );
    case "record_starting":
    case "recording":
      return (
        <main>
          <p role="status">Recording.</p>
        </main>
      );
  }
}

take(opened(window.location.href));

// The page's own clock, in seconds: one that never goes back, read the same way for every message the page sends.
function pageClock(): number {
  return performance.now() / 1000;
}

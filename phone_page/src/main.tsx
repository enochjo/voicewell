// The Phone page's thin runner: it does what the pure piece decides and draws the screen it gives, deciding nothing
// itself (CODING_STANDARDS.md, functional core, imperative shell). It hands on what arrives as it was received, and
// sends what the pure piece gives as it is.
/// <reference types="vite/client" />
import { createRoot } from "react-dom/client";
import { closedAs, readingLanguages, startSession } from "./phone_link";
import {
  type Connection,
  type Effect,
  type Happening,
  headerShown,
  nameOf,
  next,
  opened,
  type RecorderPart,
  type Screen,
  type Step,
} from "./pure_piece";
// Vite's build bundles the worklet into a file of its own and gives its address. Only the build: Vite's dev server
// would add an importScripts call to it, which a worklet doesn't have, so the page is always built (run-on-the-mac).
import recorderWorkletAddress from "./recorder_worklet.ts?worker&url";
import { SessionView } from "./session_view";

const root = createRoot(document.getElementById("page") as HTMLElement);
let screen: Screen;

// Each Phone connection the page holds open, by the name the pure piece's effects give it, with how to let go of it.
interface Held {
  readonly socket: WebSocket;
  readonly letGo: () => void;
}
const held = new Map<Connection, Held>();
// How to keep the recorder just started on each Phone connection, until the pure piece keeps it or lets it go.
const justStarted = new Map<Connection, () => void>();
// Whether the reader prefers reduced motion, read as each line is drawn.
const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
// Where in the browser's own storage the page keeps the Owner pass.
const ownerPassKey = "owner_pass";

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
    case "keep_owner_pass":
      localStorage.setItem(ownerPassKey, effect.ownerPass);
      history.replaceState(null, "", effect.address);
      return;
    case "start_session":
      void fetch(startSession.path, { method: startSession.method, headers: effect.headers })
        .then(async (response) => ({ status: response.status, text: await response.text() }))
        .then(
          ({ status, text }) => happen({ kind: "front_desk_answered", status, text }),
          () => happen({ kind: "front_desk_unreached" }),
        );
      return;
    case "connect": {
      const socket = new WebSocket(effect.address);
      hold(effect.connection, socket, () => socket.close());
      whileHeld(effect.connection, socket, "message", (event: MessageEvent<string>) => {
        happen({ kind: "message_arrived", text: event.data });
      });
      return;
    }
    case "record":
      void openRecorder(effect.mic, effect.address).then(
        (recorder) => record(effect.connection, recorder),
        () => happen({ kind: "recorder_failed" }),
      );
      return;
    case "tell_session":
      heldSocket(effect.connection).send(JSON.stringify(effect.message));
      return;
    case "send_audio":
      heldSocket(effect.connection).send(effect.frame);
      return;
    case "keep_recording":
      keepRecording(effect.connection);
      return;
    case "let_go":
      justStarted.delete(effect.connection);
      held.get(effect.connection)?.letGo();
      held.delete(effect.connection);
      return;
    case "highlight_for":
      setTimeout(() => happen({ kind: "highlight_over", correction: effect.correction }), effect.seconds * 1000);
      return;
  }
}

// Holds `socket` as the Phone connection `connection`, letting go of any it held by that name before, and hands on its
// close as the Phone link names it; the pure piece lets go of it then. A socket's error is always followed by its
// close, so the close stands for both.
function hold(connection: Connection, socket: WebSocket, letGo: () => void): void {
  held.get(connection)?.letGo();
  held.set(connection, { socket, letGo });
  whileHeld(connection, socket, "close", (event: CloseEvent) => {
    happen({ kind: "connection_closed", connection, closed: closedAs(event.code) });
  });
}

// The socket of the Phone connection `connection`, which the pure piece only sends on while the page holds it.
function heldSocket(connection: Connection): WebSocket {
  const socket = held.get(connection)?.socket;
  if (socket === undefined) {
    throw new Error(`The page sent on its ${connection} connection, which it doesn't hold`);
  }
  return socket;
}

// Keeps the recorder just started on the Phone connection `connection`, which the pure piece keeps only once.
function keepRecording(connection: Connection): void {
  const keep = justStarted.get(connection);
  if (keep === undefined) {
    throw new Error(`The page kept a recorder on its ${connection} connection, which has none just started`);
  }
  justStarted.delete(connection);
  keep();
}

// Whether `socket` is the Phone connection `connection` the page holds, rather than one it let go of.
function holds(connection: Connection, socket: WebSocket): boolean {
  return held.get(connection)?.socket === socket;
}

// Listens for `type` on `socket` only while the page holds it as `connection`, so nothing comes back from one it let
// go of.
function whileHeld<Type extends keyof WebSocketEventMap>(
  connection: Connection,
  socket: WebSocket,
  type: Type,
  listener: (event: WebSocketEventMap[Type]) => void,
): void {
  socket.addEventListener(type, (event) => {
    if (holds(connection, socket)) {
      listener(event);
    }
  });
}

interface OpenRecorder {
  readonly mic: MediaStream;
  readonly audio: AudioContext;
  readonly recorder: AudioWorkletNode;
  readonly socket: WebSocket;
}

// The mic, asked for as `micAsk` says, and the audio connection at `address`, both open; if either can't be, the mic
// is let go and this fails.
async function openRecorder(micAsk: MediaTrackConstraints, address: string): Promise<OpenRecorder> {
  const mic = await navigator.mediaDevices.getUserMedia({ audio: micAsk });
  try {
    const micRate = mic.getAudioTracks()[0]?.getSettings().sampleRate;
    // Run the page's audio at the mic's own rate, so the browser converts nothing. Firefox doesn't say its
    // mic's rate, so it records at its audio's own.
    const audio = micRate === undefined ? new AudioContext() : new AudioContext({ sampleRate: micRate });
    await audio.audioWorklet.addModule(recorderWorkletAddress);
    const recorder = new AudioWorkletNode(audio, "phone-recorder");
    const socket = new WebSocket(address);
    await new Promise((opened, failed) => {
      socket.addEventListener("open", opened);
      socket.addEventListener("error", failed);
    });
    return { mic, audio, recorder, socket };
  } catch (failure) {
    for (const track of mic.getTracks()) {
      track.stop();
    }
    throw failure;
  }
}

// Holds the just-started recorder as the Phone connection `connection`, hearing nothing until the pure piece keeps it.
function record(connection: Connection, { mic, audio, recorder, socket }: OpenRecorder): void {
  const letGo = () => {
    recorder.port.close();
    for (const track of mic.getTracks()) {
      track.stop();
    }
    void audio.close();
    socket.close();
  };
  const keep = () => {
    whileHeld(connection, socket, "message", (event: MessageEvent<string>) => {
      happen({ kind: "recorder_message_arrived", text: event.data, at: pageClock() });
    });
    recorder.port.addEventListener("message", (event: MessageEvent<Float32Array>) => {
      if (holds(connection, socket)) {
        happen({ kind: "mic_heard", samples: event.data });
      }
    });
    recorder.port.start();
    audio.createMediaStreamSource(mic).connect(recorder);
    // The recorder writes no sound, so joining it to the speaker plays nothing; it only keeps the browser running it.
    recorder.connect(audio.destination);
    void audio.resume();
  };
  hold(connection, socket, letGo);
  justStarted.set(connection, keep);
  happen({ kind: "recorder_started", rate: audio.sampleRate, at: pageClock() });
}

// Sessions belong to no named Group yet, so the page shows the app's name where the Group's name will go.
const GROUP_NAME = "Voicewell";

function Page({ screen }: { readonly screen: Screen }) {
  switch (screen.kind) {
    case "start":
      return <Choosing title="Start a session" speaks={screen.speaks} action={startAction} />;
    case "starting":
    case "joining":
      return (
        <main>
          <p role="status">Starting the session…</p>
        </main>
      );
    case "start_failed":
    case "session_lost":
      return <Choosing title="Start a session" speaks={screen.speaks} action={startAction} why={screen.why} />;
    case "in_session":
      if (!screen.joined) {
        return (
          <Choosing
            title="You're invited"
            speaks={screen.speaks}
            action={{ label: "Join", happening: () => ({ kind: "join_tapped" }) }}
          />
        );
      }
      return (
        <main>
          <Header screen={screen} />
          <Recorder part={screen.recorder} />
          <SessionView screen={screen} reducedMotion={reducedMotion.matches} />
        </main>
      );
  }
}

interface Action {
  readonly label: string;
  readonly happening: () => Happening;
}

const startAction: Action = {
  label: "Start session",
  happening: () => ({ kind: "start_tapped", ownerPass: localStorage.getItem(ownerPassKey) }),
};

// Every Reading language a reader may say they speak, in the order offered, each with its name in its own script.
const speakChoices = Object.keys(readingLanguages).map((code) => ({ code, name: nameOf(code) }));

// The start and join screens: the Group's name, the "I speak" grid of every Reading language, and Start or Join, which
// shows once a language is chosen.
function Choosing({
  title,
  speaks,
  action,
  why,
}: {
  readonly title: string;
  readonly speaks: string | null;
  readonly action: Action;
  readonly why?: string;
}) {
  return (
    <main style={{ display: "flex", flexDirection: "column", gap: "0.8em", padding: "1em" }}>
      <h1 style={{ fontSize: "1.4em", margin: 0 }}>{title}</h1>
      <p style={{ margin: 0, opacity: 0.6 }}>{GROUP_NAME}</p>
      {why === undefined ? null : <p role="alert">{why}</p>}
      <p style={{ margin: 0, fontWeight: 600, fontSize: "0.8em", textTransform: "uppercase" }}>I speak</p>
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "0.5em" }}>
        {speakChoices.map(({ code, name }) => (
          <button
            key={code}
            type="button"
            aria-pressed={code === speaks}
            onClick={() => happen({ kind: "speaks_chosen", language: code })}
            style={{
              padding: "0.6em",
              borderRadius: "0.8em",
              textAlign: "left",
              border: code === speaks ? "2px solid #4f46e5" : "1px solid #e7e8ec",
              background: code === speaks ? "#eef0ff" : "#fff",
            }}
          >
            {name}
          </button>
        ))}
      </div>
      <button type="button" disabled={speaks === null} onClick={() => happen(action.happening())}>
        {action.label}
      </button>
    </main>
  );
}

// The compact header at the top: the recording light, the Group's name and "I speak ▾" on one line; the language tag
// and how many are here on the second.
function Header({ screen }: { readonly screen: Extract<Screen, { readonly kind: "in_session" }> }) {
  const { tag, here } = headerShown(screen);
  return (
    <header style={{ padding: "0.3em 0 0.5em", borderBottom: "1px solid #e7e8ec", marginBottom: "0.6em" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "0.5em" }}>
        <strong style={{ display: "flex", alignItems: "center", gap: "0.4em" }}>
          {screen.recorder.kind === "recording" ? (
            <span
              title="Recording on this phone"
              style={{ width: "0.5em", height: "0.5em", borderRadius: "50%", background: "#ef4444" }}
            />
          ) : null}
          {GROUP_NAME}
        </strong>
        <label style={{ fontSize: "0.8em" }}>
          I speak{" "}
          <select
            value={screen.speaks ?? ""}
            onChange={(event) => happen({ kind: "speaks_chosen", language: event.target.value })}
          >
            {speakChoices.map(({ code, name }) => (
              <option key={code} value={code}>
                {name}
              </option>
            ))}
          </select>
        </label>
      </div>
      <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.75em", opacity: 0.7 }}>
        <span>{tag}</span>
        <span>{here}</span>
      </div>
    </header>
  );
}

function Recorder({ part }: { readonly part: RecorderPart }) {
  switch (part.kind) {
    case "ready":
      return (
        <>
          <p role="status">The session is ready.</p>
          <button type="button" onClick={() => happen({ kind: "record_tapped" })}>
            Record
          </button>
        </>
      );
    // The header's recording light shows the Phone records.
    case "record_starting":
    case "recording":
      return null;
  }
}

take(opened(window.location.href, navigator.languages));

// The page's own clock, in seconds: one that never goes back, read the same way for every message the page sends.
function pageClock(): number {
  return performance.now() / 1000;
}

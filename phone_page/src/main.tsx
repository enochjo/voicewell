// The Phone page's thin runner: it does what the pure piece decides and draws the screen it gives, deciding nothing
// itself (CODING_STANDARDS.md, functional core, imperative shell). It hands on what arrives as it was received, and
// sends what the pure piece gives as it is.
/// <reference types="vite/client" />
import { type CSSProperties, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { ACCENT, CopyLinkButton, FILLED_CAPSULE, PLAIN_CAPSULE, QrCode, ShareLinkButton } from "./inviting";
import { closedAs, readingLanguages, startProgress, startSession } from "./phone_link";
import {
  aboutSession,
  type Connection,
  copyLinkLabel,
  type Effect,
  GROUP_NAME,
  type Happening,
  INVITE_BUBBLE,
  inviteShown,
  menuItems,
  menuTitle,
  nameOf,
  namingCard,
  next,
  opened,
  type RecorderPart,
  type Screen,
  type Step,
  startLabel,
  startUpBar,
} from "./pure_piece";
// Vite's build bundles the worklet into a file of its own and gives its address. Only the build: Vite's dev server
// would add an importScripts call to it, which a worklet doesn't have, so the page is always built (run-on-the-mac).
import recorderWorkletAddress from "./recorder_worklet.ts?worker&url";
import { SessionView, Words } from "./session_view";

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
// Where in the browser's own storage the page keeps the Owner pass, and the mark that gets it back into its session.
const ownerPassKey = "owner_pass";
const markKey = "mark";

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
    case "keep_mark":
      localStorage.setItem(markKey, effect.mark);
      return;
    case "ask_progress":
      setTimeout(() => {
        void fetch(startProgress.path, { method: startProgress.method, headers: effect.headers })
          .then((response) => response.text())
          .then(
            (text) => happen({ kind: "progress_answered", text, at: pageClock() }),
            () => happen({ kind: "progress_unreached" }),
          );
      }, effect.after * 1000);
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
    // Only a secure page may copy, so over the Mac's plain address nothing is copied; nor is a refused copy.
    case "copy":
      void navigator.clipboard?.writeText(effect.text).then(
        () => happen({ kind: "link_copied" }),
        () => undefined,
      );
      return;
    case "copied_for":
      setTimeout(() => happen({ kind: "copied_over" }), effect.seconds * 1000);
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

function Page({ screen }: { readonly screen: Screen }) {
  switch (screen.kind) {
    case "start":
      return <Choosing title="Start a session" speaks={screen.speaks} action={startAction(screen)} />;
    case "starting_up": {
      const bar = startUpBar(screen, pageClock());
      if (bar !== null) {
        return <StartUpBar label={bar.label} filled={bar.filled} />;
      }
      return (
        <main>
          <p role="status">Starting the session…</p>
        </main>
      );
    }
    case "starting":
    case "joining":
      return (
        <main>
          <p role="status">Starting the session…</p>
        </main>
      );
    case "start_failed":
    case "session_lost":
      return <Choosing title="Start a session" speaks={screen.speaks} action={startAction(screen)} why={screen.why} />;
    case "session_ended":
      return <Ended screen={screen} />;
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
          <Recorder part={screen.recorder} />
          <InviteBubble link={inviteShown(screen, window.location.href)} />
          <SessionView
            screen={screen}
            reducedMotion={reducedMotion.matches}
            tapped={(bubble) => happen({ kind: "bubble_tapped", bubble })}
          />
          <NamingCard screen={screen} />
          <Menu screen={screen} />
        </main>
      );
  }
}

interface Action {
  readonly label: string;
  readonly happening: () => Happening;
}

function startAction(screen: Screen): Action {
  return {
    label: startLabel(screen),
    happening: () => ({ kind: "start_tapped", ownerPass: localStorage.getItem(ownerPassKey) }),
  };
}

// The start-up bar: what the start is doing, and a bar filled as far as `filled`, from 0 to 1. It is redrawn as each
// answer comes, every 2 s, and slides between them.
function StartUpBar({ label, filled }: { readonly label: string; readonly filled: number }) {
  return (
    <main style={{ display: "flex", flexDirection: "column", gap: "0.8em", padding: "1em" }}>
      <p role="status" style={{ margin: 0, fontWeight: 600 }}>
        {label}
      </p>
      <div
        role="progressbar"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(filled * 100)}
        style={{ height: "0.5em", borderRadius: "0.25em", background: "#e7e8ec", overflow: "hidden" }}
      >
        <div
          style={{
            height: "100%",
            width: `${filled * 100}%`,
            borderRadius: "0.25em",
            background: "#4f46e5",
            transition: reducedMotion.matches ? undefined : "width 2s linear",
          }}
        />
      </div>
    </main>
  );
}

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

// The session has ended: one line saying so, the captions gone, and on the Host's page a capsule Start.
function Ended({ screen }: { readonly screen: Extract<Screen, { readonly kind: "session_ended" }> }) {
  return (
    <main
      style={{
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        justifyContent: "center",
        gap: 16,
        minHeight: "100dvh",
        padding: MARGIN,
        boxSizing: "border-box",
        textAlign: "center",
      }}
    >
      <p role="status" style={{ margin: 0, fontSize: 20, fontWeight: 600 }}>
        This session has ended
      </p>
      <p style={{ margin: 0, color: GREY }}>{GROUP_NAME}</p>
      {screen.hosted ? (
        <button
          type="button"
          onClick={() => happen(startAction(screen).happening())}
          style={{ ...FILLED_CAPSULE, ...WIDE_CAPSULE, maxWidth: 320 }}
        >
          {startAction(screen).label}
        </button>
      ) : null}
    </main>
  );
}

// The Host's first Bubble: the Invite link's QR code and Share link. It scrolls away like any other; a Guest's page
// shows none.
function InviteBubble({ link }: { readonly link: string | null }) {
  if (link === null) {
    return null;
  }
  return (
    <div
      style={{
        display: "flex",
        gap: "0.9em",
        alignItems: "center",
        backgroundColor: "#f0f0f4",
        borderRadius: "1em",
        padding: "0.6em 0.75em",
        marginBottom: "0.6em",
      }}
    >
      <QrCode link={link} size={112} />
      <div style={{ flex: 1 }}>
        <div style={{ fontWeight: 600 }}>{INVITE_BUBBLE.title}</div>
        <p style={{ margin: "0.15em 0 0.6em", fontSize: "0.8em", color: GREY }}>{INVITE_BUBBLE.hint}</p>
        <ShareLinkButton link={link} />
        <p style={{ margin: "0.5em 0 0", fontSize: "0.7em", color: GREY }}>{INVITE_BUBBLE.note}</p>
      </div>
    </div>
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
    // The ring around the menu button shows the Phone records.
    case "record_starting":
    case "recording":
      return null;
  }
}

// The tapped Bubble grown into the naming card over the frosted feed: who said it and what, "Who is this?", a text
// box and Save. It sits at the top of what the screen shows beside the keyboard, so the keyboard never covers it.
function NamingCard({ screen }: { readonly screen: Extract<Screen, { readonly kind: "in_session" }> }) {
  const card = namingCard(screen);
  const shown = useShownArea();
  if (card === null) {
    return null;
  }
  return (
    <>
      <style>{`@keyframes ${NAMING_GROW} { from { transform: scale(0.94); opacity: 0.4; } }`}</style>
      <button type="button" aria-label="Close" style={FROSTED} onClick={() => happen({ kind: "naming_closed" })} />
      <form
        style={{
          ...GROWN_BUBBLE,
          top: shown.top + MARGIN,
          maxHeight: shown.height - 2 * MARGIN,
          animation: reducedMotion.matches ? undefined : `${NAMING_GROW} 0.2s ease-out`,
        }}
        onSubmit={(event) => {
          event.preventDefault();
          happen({ kind: "name_saved", name: String(new FormData(event.currentTarget).get("name") ?? "") });
        }}
      >
        <div style={{ fontSize: 15, color: GREY, marginBottom: 2 }}>{card.who} said</div>
        <div style={{ fontSize: 17, marginBottom: 14 }}>
          “<Words words={card.said} />”
        </div>
        <label style={{ display: "block", fontWeight: 600, marginBottom: 8 }} htmlFor="voice-name">
          Who is this?
        </label>
        <input
          id="voice-name"
          name="name"
          placeholder="Their name"
          autoComplete="off"
          autoCapitalize="words"
          enterKeyHint="done"
          // biome-ignore lint/a11y/noAutofocus: the card opens only to type a name, so the keyboard rises with it.
          autoFocus
          style={TEXT_BOX}
        />
        <button type="submit" style={SAVE}>
          Save
        </button>
      </form>
    </>
  );
}

// The one menu button, floating at the top right over the captions, ringed while the mic is on. Tapped, it grows into
// its panel from its own corner, keeping its round corners, its ≡ turned × in the same spot.
function Menu({ screen }: { readonly screen: Extract<Screen, { readonly kind: "in_session" }> }) {
  const ring = screen.recorder.kind === "recording" ? MIC_RING : "";
  const toggle = (
    <button
      type="button"
      aria-label={screen.menu === "closed" ? "Menu" : "Close menu"}
      aria-expanded={screen.menu !== "closed"}
      onClick={() => happen({ kind: "menu_tapped" })}
      style={MENU_BUTTON}
    >
      {screen.menu === "closed" ? "≡" : "×"}
    </button>
  );
  if (screen.menu === "closed") {
    return <div style={{ ...GLASS, ...AT_THE_CORNER, boxShadow: ring }}>{toggle}</div>;
  }
  const back = screen.menu !== "items";
  return (
    <>
      <style>{`@keyframes ${MENU_GROW} { from { clip-path: inset(0 0 calc(100% - ${BUTTON}px) calc(100% - ${BUTTON}px) round ${RADIUS}px); } }`}</style>
      <div
        style={{
          ...GLASS,
          ...AT_THE_CORNER,
          width: `min(355px, calc(100vw - ${2 * MARGIN}px))`,
          height: "auto",
          maxHeight: `calc(100dvh - ${2 * MARGIN}px)`,
          overflowY: "auto",
          boxShadow: [ring, "0 12px 40px rgba(0,0,0,0.22)"].filter(Boolean).join(", "),
          animation: reducedMotion.matches ? undefined : `${MENU_GROW} 0.25s ease-out`,
        }}
      >
        <div style={{ display: "flex", alignItems: "center", height: BUTTON, paddingLeft: back ? 4 : 16 }}>
          {back ? (
            <button
              type="button"
              aria-label="Back"
              onClick={() => happen({ kind: "menu_back_tapped" })}
              style={{ ...MENU_BUTTON, color: ACCENT, fontSize: 28 }}
            >
              ‹
            </button>
          ) : null}
          <strong style={{ flex: 1, fontSize: 17 }}>{menuTitle(screen)}</strong>
          {toggle}
        </div>
        <div style={{ padding: `0 ${MARGIN + 4}px ${MARGIN + 4}px` }}>
          <MenuPanel screen={screen} />
        </div>
      </div>
    </>
  );
}

// What the open menu shows below its title: its items, or one item's own panel.
function MenuPanel({ screen }: { readonly screen: Extract<Screen, { readonly kind: "in_session" }> }) {
  switch (screen.menu) {
    case "closed":
      return null;
    case "items":
      return (
        <>
          <p style={{ margin: "0 0 6px", fontSize: 13, color: GREY }}>{aboutSession(screen)}</p>
          {menuItems(screen).map(({ item, label, value, look }) =>
            look === "ends" ? (
              <button
                key={item}
                type="button"
                onClick={() => happen({ kind: "menu_item_tapped", item })}
                style={{ ...ROW, color: RED, justifyContent: "center", borderBottom: "none" }}
              >
                {label}
              </button>
            ) : (
              <button key={item} type="button" onClick={() => happen({ kind: "menu_item_tapped", item })} style={ROW}>
                <span style={{ flex: 1 }}>{label}</span>
                {value === null ? null : <span style={{ color: GREY }}>{value}</span>}
                {look === "opens" ? <span style={{ color: "#c7c7cc", marginLeft: 8 }}>›</span> : null}
              </button>
            ),
          )}
        </>
      );
    case "invite_people": {
      const link = inviteShown(screen, window.location.href);
      if (link === null) {
        return null;
      }
      return (
        <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 8 }}>
          <QrCode link={link} size={190} />
          <p style={{ margin: "2px 0 6px", fontSize: 13, color: GREY }}>Point a phone’s camera here</p>
          <ShareLinkButton link={link} style={WIDE_CAPSULE} />
          <CopyLinkButton
            label={copyLinkLabel(screen)}
            copy={() => happen({ kind: "copy_link_tapped", link })}
            style={WIDE_CAPSULE}
          />
        </div>
      );
    }
    case "end_session":
      return (
        <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          <p style={{ margin: "0 0 6px", fontSize: 15, color: GREY }}>Captions stop on every phone.</p>
          <button
            type="button"
            onClick={() => happen({ kind: "end_confirmed" })}
            style={{ ...FILLED_CAPSULE, ...WIDE_CAPSULE, background: RED }}
          >
            End for everyone
          </button>
          <button
            type="button"
            onClick={() => happen({ kind: "menu_back_tapped" })}
            style={{ ...PLAIN_CAPSULE, ...WIDE_CAPSULE }}
          >
            Cancel
          </button>
        </div>
      );
    case "i_speak":
      return (
        <>
          {speakChoices.map(({ code, name }) => (
            <button
              key={code}
              type="button"
              aria-pressed={code === screen.speaks}
              onClick={() => happen({ kind: "speaks_chosen", language: code })}
              style={ROW}
            >
              <span style={{ flex: 1 }}>{name}</span>
              {code === screen.speaks ? <span style={{ color: ACCENT }}>✓</span> : null}
            </button>
          ))}
        </>
      );
  }
}

// The part of the page the screen shows, in page pixels from its top: all of it, or what the keyboard leaves.
function useShownArea(): { readonly top: number; readonly height: number } {
  const read = () => ({
    top: window.visualViewport?.offsetTop ?? 0,
    height: window.visualViewport?.height ?? window.innerHeight,
  });
  const [shown, setShown] = useState(read);
  useEffect(() => {
    const update = () => setShown(read());
    window.visualViewport?.addEventListener("resize", update);
    window.visualViewport?.addEventListener("scroll", update);
    return () => {
      window.visualViewport?.removeEventListener("resize", update);
      window.visualViewport?.removeEventListener("scroll", update);
    };
  }, []);
  return shown;
}

// The naming card's look, as Apple's own apps: one margin, round corners kept as the Bubble grows, a capsule Save.
const NAMING_GROW = "naming-grow";
const MARGIN = 12;
const GREY = "#8e8e93";
const RED = "#ff3b30";
const FROSTED: CSSProperties = {
  position: "fixed",
  inset: 0,
  border: "none",
  background: "rgba(255,255,255,0.45)",
  backdropFilter: "blur(6px)",
  WebkitBackdropFilter: "blur(6px)",
};
const GROWN_BUBBLE: CSSProperties = {
  position: "fixed",
  left: MARGIN,
  right: MARGIN,
  overflowY: "auto",
  boxSizing: "border-box",
  background: "#f0f0f4",
  borderRadius: "1em",
  padding: 16,
  boxShadow: "0 12px 40px rgba(0,0,0,0.22)",
};
// 17px text, as iOS zooms into a text box whose text is smaller than 16px.
const TEXT_BOX: CSSProperties = {
  display: "block",
  width: "100%",
  boxSizing: "border-box",
  padding: "12px 16px",
  fontSize: 17,
  borderRadius: 22,
  border: "none",
  background: "#fff",
  boxShadow: "0 0 0 0.5px #d1d1d6",
};
// The menu's look: the button's own corner radius carried to the panel it grows into, both pinned at one corner.
const MENU_GROW = "menu-grow";
const BUTTON = 44;
const RADIUS = BUTTON / 2;
const MIC_RING = "0 0 0 2.5px #34c759";
const GLASS: CSSProperties = {
  background: "rgba(246,246,248,0.78)",
  backdropFilter: "blur(18px) saturate(180%)",
  WebkitBackdropFilter: "blur(18px) saturate(180%)",
};
const AT_THE_CORNER: CSSProperties = {
  position: "fixed",
  top: MARGIN,
  right: MARGIN,
  width: BUTTON,
  height: BUTTON,
  boxSizing: "border-box",
  borderRadius: RADIUS,
};
const MENU_BUTTON: CSSProperties = {
  width: BUTTON,
  height: BUTTON,
  flexShrink: 0,
  border: "none",
  background: "none",
  fontSize: 20,
  color: "#3c3c43",
};
const ROW: CSSProperties = {
  display: "flex",
  alignItems: "center",
  width: "100%",
  padding: "11px 0",
  border: "none",
  borderBottom: "0.5px solid rgba(60,60,67,0.18)",
  background: "none",
  fontSize: 17,
  textAlign: "left",
  color: "#000",
};
const WIDE_CAPSULE: CSSProperties = { width: "100%", padding: "12px 16px", fontSize: 17 };
const SAVE: CSSProperties = {
  display: "block",
  width: "100%",
  marginTop: 8,
  padding: "13px 16px",
  borderRadius: 999,
  border: "none",
  fontSize: 17,
  fontWeight: 600,
  background: ACCENT,
  color: "#fff",
};

take(opened(window.location.href, navigator.languages, localStorage.getItem(markKey)));

// The page's own clock, in seconds: one that never goes back, read the same way for every message the page sends.
function pageClock(): number {
  return performance.now() / 1000;
}

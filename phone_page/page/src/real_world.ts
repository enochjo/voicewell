// The Real World: the Front desk, the session's Phone connections, the mic, the clipboard, Stripe's Checkout tab,
// Google sign-in, the browser's own storage and its clock, as the shipped Phone page meets them.
/// <reference types="vite/client" />

import { realClock } from "./clock";
import {
  account,
  becomeAMember,
  buy,
  closedAs,
  deleteAccount,
  endStart,
  groups,
  makeGroup,
  refund,
  sessionReceipt,
  signIn as signInAsk,
  signOut,
  startProgress,
  startSession,
} from "./phone_link";
import { type Ask, type Connection, type Effect, keptMenuPlace, readMenuPlace, type SignInEffect } from "./pure_piece";
// Vite's build bundles the worklet into a file of its own and gives its address. Only the build: Vite's dev server
// would add an importScripts call to it, which a worklet doesn't have, so the page is always built (run-on-the-mac).
import recorderWorkletAddress from "./recorder_worklet.ts?worker&url";
import type { MakeWorld, Told, World } from "./world";

// Where in the browser's own storage the page keeps its sign-in mark, and the mark that gets it back into its session.
const signInKey = "sign_in";
// Where each sign-in signed out of here is kept until it has ended: under a key of its own, this then its mark, so tabs
// signing out at once never lose one another's.
const oldSignInKey = "old_sign_in:";
const markKey = "mark";
// Where it keeps the Group and My language of the last start, for Start to offer next time.
const startKey = "start";
// Where it keeps where the reader dragged the menu button; an older page kept its first place too, under menu_button.
const menuPlaceKey = "menu_dragged";
// Each Phone page ask of signing in, by the name the pure piece's effects give it.
const signInAsks = { account, sign_in: signInAsk } as const;

// Each Phone connection the page holds open, by the name the pure piece's effects give it, with how to let go of it.
interface Held {
  readonly socket: WebSocket;
  readonly letGo: () => void;
}

/** The World the shipped Phone page lives in. */
export const realWorld: MakeWorld = (told: Told): World => {
  const { happened, signInHappened } = told;
  const held = new Map<Connection, Held>();
  // Each Phone connection whose recorder is on its way, until it is open, fails or is let go of.
  const awaitedRecorders = new Map<Connection, Promise<OpenRecorder>>();
  // How to keep the recorder just started on each Phone connection, until the pure piece keeps it or lets it go.
  const justStarted = new Map<Connection, () => void>();
  // The tab opened for Stripe's Checkout page as Buy was last tapped, or null when the browser opened none.
  let checkoutTab: Window | null = null;

  const { now, after } = realClock;

  // Makes an ask of the Front desk where `link` says, telling its answer to `answered`, or `unreached` if none
  // came in the time it has, each with the headers it was made with.
  function ask(
    link: { readonly path: string; readonly method: string },
    { after: wait, within, headers }: Ask,
    answered: (answer: { readonly text: string; readonly headers: Ask["headers"] }) => void,
    unreached: (unanswered: { readonly headers: Ask["headers"] }) => void,
  ): void {
    after(wait, () => {
      const givingUp = new AbortController();
      const stopWaiting = after(within, () => givingUp.abort());
      void fetch(link.path, { method: link.method, headers, signal: givingUp.signal })
        .then((response) => response.text())
        .finally(stopWaiting)
        .then(
          (text) => answered({ text, headers }),
          () => unreached({ headers }),
        );
    });
  }

  function carryOut(effect: Effect | SignInEffect): void {
    switch (effect.kind) {
      case "ask_front_desk":
        ask(
          signInAsks[effect.ask],
          effect,
          (answer) => signInHappened({ kind: "sign_in_answered", ...answer }),
          (unanswered) => signInHappened({ kind: "sign_in_unreached", ...unanswered }),
        );
        return;
      case "ask_sign_out":
        ask(
          signOut,
          effect,
          (answer) => signInHappened({ kind: "sign_out_answered", ...answer }),
          (unanswered) => signInHappened({ kind: "sign_out_unreached", ...unanswered }),
        );
        return;
      case "keep_old_sign_in":
        localStorage.setItem(oldSignInKey + effect.mark, "");
        return;
      case "forget_old_sign_in":
        localStorage.removeItem(oldSignInKey + effect.mark);
        return;
      case "keep_sign_in":
        if (effect.mark === null) {
          localStorage.removeItem(signInKey);
        } else {
          localStorage.setItem(signInKey, effect.mark);
        }
        return;
      case "ask_buy":
        // Opened as the person taps, so the browser lets it open; the page, and any session, stays in this tab.
        checkoutTab = window.open("", "_blank");
        ask(
          buy,
          effect,
          (answer) => signInHappened({ kind: "buy_answered", ...answer }),
          (unanswered) => signInHappened({ kind: "buy_unreached", ...unanswered }),
        );
        return;
      case "ask_refund":
        ask(
          refund,
          effect,
          (answer) => signInHappened({ kind: "refund_answered", ...answer }),
          (unanswered) => signInHappened({ kind: "refund_unreached", ...unanswered }),
        );
        return;
      case "ask_delete_account":
        ask(
          deleteAccount,
          effect,
          (answer) => signInHappened({ kind: "delete_account_answered", ...answer }),
          (unanswered) => signInHappened({ kind: "delete_account_unreached", ...unanswered }),
        );
        return;
      case "open_checkout":
        if (checkoutTab === null) {
          window.location.assign(effect.address);
        } else {
          checkoutTab.location.assign(effect.address);
        }
        return;
      case "close_checkout":
        checkoutTab?.close();
        checkoutTab = null;
        return;
      case "ask_groups": {
        const [asked, answered, unreached] =
          effect.ask === "groups"
            ? ([groups, "groups_answered", "groups_unreached"] as const)
            : ([makeGroup, "group_made_answered", "group_made_unreached"] as const);
        ask(
          asked,
          effect,
          (answer) => signInHappened({ kind: answered, ...answer }),
          (unanswered) => signInHappened({ kind: unreached, ...unanswered }),
        );
        return;
      }
      case "keep_start":
        localStorage.setItem(startKey, effect.kept);
        return;
      case "start_session":
        ask(
          startSession,
          effect,
          ({ text }) => happened({ kind: "front_desk_answered", text }),
          () => happened({ kind: "front_desk_unreached" }),
        );
        return;
      case "keep_mark":
        localStorage.setItem(markKey, effect.mark);
        return;
      case "ask_progress":
        ask(
          startProgress,
          effect,
          ({ text }) => happened({ kind: "progress_answered", text, at: now() }),
          () => happened({ kind: "progress_unreached" }),
        );
        return;
      case "unanswered_in":
        after(effect.seconds, () =>
          (effect.asked === "start" ? happened : signInHappened)({ kind: "still_unanswered" }),
        );
        return;
      case "ask_due_in":
        after(effect.seconds, () => signInHappened({ kind: "ask_due", ask: effect.ask }));
        return;
      case "connect": {
        const socket = new WebSocket(effect.address);
        // Closed while still opening, a connection comes back as dropped.
        const stopWaiting = after(effect.within, () => socket.close());
        socket.addEventListener("open", stopWaiting);
        hold(effect.connection, socket, () => {
          stopWaiting();
          socket.close();
        });
        whileHeld(effect.connection, socket, "message", (event: MessageEvent<string>) => {
          happened({ kind: "message_arrived", text: event.data });
        });
        return;
      }
      case "record": {
        const recorder = openRecorder(effect.mic, effect.address);
        awaitedRecorders.set(effect.connection, recorder);
        // Whether the page still waits for this one, having neither let go of it nor asked for another since.
        const awaited = () =>
          awaitedRecorders.get(effect.connection) === recorder && awaitedRecorders.delete(effect.connection);
        void recorder.then(
          (open) => (awaited() ? record(effect.connection, open) : closed(open)),
          () => (awaited() ? happened({ kind: "recorder_failed" }) : undefined),
        );
        return;
      }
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
        awaitedRecorders.delete(effect.connection);
        justStarted.delete(effect.connection);
        held.get(effect.connection)?.letGo();
        held.delete(effect.connection);
        return;
      case "just_corrected_for":
        after(effect.seconds, () => happened({ kind: "just_corrected_over", correction: effect.correction }));
        return;
      // Only a secure page may copy, so over the Mac's plain address nothing is copied; nor is a refused copy.
      case "copy":
        void navigator.clipboard?.writeText(effect.text).then(
          () => happened({ kind: "link_copied" }),
          () => undefined,
        );
        return;
      // Only a secure page may share, so over the Mac's plain address no sheet opens; closing it unshared is no failure.
      case "share":
        void navigator.share?.({ url: effect.link }).catch(() => undefined);
        return;
      case "copied_for":
        after(effect.seconds, () => happened({ kind: "copied_over" }));
        return;
      case "end_start":
        ask(
          endStart,
          effect,
          (answer) => happened({ kind: "start_end_answered", ...answer }),
          (unanswered) => happened({ kind: "start_end_unreached", ...unanswered }),
        );
        return;
      case "ask_receipt":
        ask(
          sessionReceipt,
          effect,
          (answer) => happened({ kind: "receipt_answered", ...answer }),
          (unanswered) => happened({ kind: "receipt_unreached", ...unanswered }),
        );
        return;
      case "ask_membership":
        ask(
          becomeAMember,
          effect,
          (answer) => happened({ kind: "membership_answered", ...answer }),
          (unanswered) => happened({ kind: "membership_unreached", ...unanswered }),
        );
        return;
    }
  }

  // Holds `socket` as the Phone connection `connection`, letting go of any held by that name, and hands on its close,
  // which always follows an error too, as the Phone link names it.
  function hold(connection: Connection, socket: WebSocket, letGo: () => void): void {
    held.get(connection)?.letGo();
    held.set(connection, { socket, letGo });
    whileHeld(connection, socket, "close", (event: CloseEvent) => {
      happened({ kind: "connection_closed", connection, closed: closedAs(event.code) });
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

  // Listens for `type` on `socket` only while the page holds it as `connection`, so nothing comes back from one it
  // let go of.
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

  // Holds the just-started recorder as the Phone connection `connection`, hearing nothing until the pure piece keeps
  // it.
  function record(connection: Connection, open: OpenRecorder): void {
    const { mic, audio, recorder, socket } = open;
    const keep = () => {
      whileHeld(connection, socket, "message", (event: MessageEvent<string>) => {
        happened({ kind: "recorder_message_arrived", text: event.data, at: now() });
      });
      recorder.port.addEventListener("message", (event: MessageEvent<Float32Array>) => {
        if (holds(connection, socket)) {
          happened({ kind: "mic_heard", samples: event.data });
        }
      });
      recorder.port.start();
      audio.createMediaStreamSource(mic).connect(recorder);
      // The recorder writes no sound, so joining it to the speaker plays nothing; it only keeps the browser running it.
      recorder.connect(audio.destination);
    };
    hold(connection, socket, () => closed(open));
    justStarted.set(connection, keep);
    happened({ kind: "recorder_started", rate: audio.sampleRate, at: now() });
  }

  return {
    opening: {
      address: window.location.href,
      languages: navigator.languages,
      keptMark: localStorage.getItem(markKey),
      keptStart: localStorage.getItem(startKey),
      keptSignIn: localStorage.getItem(signInKey),
      oldSignIns: Object.keys(localStorage)
        .filter((key) => key.startsWith(oldSignInKey))
        .map((key) => key.slice(oldSignInKey.length)),
      menuPlace: readMenuPlace(localStorage.getItem(menuPlaceKey)),
      popUp: "closed",
    },
    carryOut,
    // Every answer comes later, so the page is drawn at once.
    opened: (draw) => draw(),
    keepMenuPlace: (place) => localStorage.setItem(menuPlaceKey, keptMenuPlace(place)),
    // Nothing outside the page looks at what it shows.
    shows: () => undefined,
    clock: realClock,
    showGoogleButton: (parent, clientId) => {
      let shown = true;
      void loadGoogle().then((google) => {
        google.accounts.id.initialize({
          client_id: clientId,
          callback: (answer) => signInHappened({ kind: "google_signed_in", idToken: answer.credential }),
        });
        if (shown) {
          google.accounts.id.renderButton(parent, {
            theme: "outline",
            size: "large",
            text: "continue_with",
            shape: "rectangular",
            width: Math.min(parent.clientWidth, GOOGLE_WIDEST),
          });
        }
      });
      return () => {
        shown = false;
      };
    },
  };
};

interface OpenRecorder {
  readonly mic: MediaStream;
  readonly audio: AudioContext;
  readonly recorder: AudioWorkletNode;
  readonly socket: WebSocket;
}

// Lets go of an open recorder: its mic, its audio and its connection.
function closed({ mic, audio, recorder, socket }: OpenRecorder): void {
  recorder.port.close();
  stopped(mic);
  void audio.close();
  socket.close();
}

function stopped(mic: MediaStream): void {
  for (const track of mic.getTracks()) {
    track.stop();
  }
}

// How long the page's audio may take to start running, in seconds, before the phone is taken to want a tap first, as
// it never says so. Guessed.
const AUDIO_STARTS_WITHIN = 2;

// The mic, asked for as `micAsk` says, its audio running, and the audio connection at `address`, open; if any can't be,
// as when the phone wants a tap first, the mic is let go and this fails.
async function openRecorder(micAsk: MediaTrackConstraints, address: string): Promise<OpenRecorder> {
  const mic = await navigator.mediaDevices.getUserMedia({ audio: micAsk });
  let audio: AudioContext | null = null;
  try {
    const micRate = mic.getAudioTracks()[0]?.getSettings().sampleRate;
    // Run the page's audio at the mic's own rate, so the browser converts nothing. Firefox doesn't say its
    // mic's rate, so it records at its audio's own.
    audio = micRate === undefined ? new AudioContext() : new AudioContext({ sampleRate: micRate });
    const running = audio.resume();
    await audio.audioWorklet.addModule(recorderWorkletAddress);
    const recorder = new AudioWorkletNode(audio, "phone-recorder");
    await new Promise<void>((started, failed) => {
      running.then(started, failed);
      realClock.after(AUDIO_STARTS_WITHIN, () => failed(new Error("The phone didn't start the page's audio")));
    });
    const socket = new WebSocket(address);
    await new Promise((opened, failed) => {
      socket.addEventListener("open", opened);
      socket.addEventListener("error", failed);
    });
    return { mic, audio, recorder, socket };
  } catch (failure) {
    stopped(mic);
    void audio?.close();
    throw failure;
  }
}

// What of Google's sign-in script the page uses (developers.google.com/identity/gsi/web/reference/js-reference).
interface GoogleIdentity {
  readonly accounts: {
    readonly id: {
      initialize(options: { client_id: string; callback: (answer: { credential: string }) => void }): void;
      renderButton(
        parent: HTMLElement,
        options: {
          theme: "outline";
          size: "large";
          text: "continue_with";
          shape: "rectangular";
          width: number;
        },
      ): void;
    };
  };
}

// Google's sign-in script, loaded once, the first time the page offers its button.
let googleLoaded: Promise<GoogleIdentity> | undefined;
function loadGoogle(): Promise<GoogleIdentity> {
  googleLoaded ??= new Promise((loaded, failed) => {
    const script = document.createElement("script");
    script.src = "https://accounts.google.com/gsi/client";
    script.addEventListener("load", () => loaded((window as unknown as { google: GoogleIdentity }).google));
    script.addEventListener("error", failed);
    document.head.append(script);
  });
  return googleLoaded;
}

// The widest Google draws its sign-in button, in pixels: Google's limit, not the page's look.
const GOOGLE_WIDEST = 400;

// The Phone page's thin runner: it does what the pure piece decides and draws the screen it gives, deciding nothing
// itself (CODING_STANDARDS.md, functional core, imperative shell). It hands on what arrives as it was received, and
// sends what the pure piece gives as it is.
/// <reference types="vite/client" />
import { type CSSProperties, type ReactNode, useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { CopyLinkButton, QrCode, ShareLinkButton } from "./inviting";
import {
  account,
  becomeAMember,
  buy,
  closedAs,
  deleteAccount,
  groups,
  makeGroup,
  refund,
  signIn as signInAsk,
  signOut,
  startProgress,
  startSession,
  targetLanguages,
} from "./phone_link";
import {
  aboutSession,
  type Connection,
  copyLinkLabel,
  type Effect,
  GROUP_NAME,
  type GroupShown,
  type Happening,
  INVITE_BUBBLE,
  inviteShown,
  membershipShown,
  menuItems,
  menuTitle,
  nameOf,
  namingCard,
  next,
  nextSignIn,
  opened,
  type RecorderPart,
  type Screen,
  type SignIn,
  type SignInHappening,
  type SignInStep,
  type Step,
  signInMark,
  signInOpened,
  signInShown,
  startLabel,
  startUpBar,
} from "./pure_piece";
// Vite's build bundles the worklet into a file of its own and gives its address. Only the build: Vite's dev server
// would add an importScripts call to it, which a worklet doesn't have, so the page is always built (run-on-the-mac).
import recorderWorkletAddress from "./recorder_worklet.ts?worker&url";
import { SessionView, Words } from "./session_view";

const root = createRoot(document.getElementById("page") as HTMLElement);
let screen: Screen;
let signIn: SignIn;

// Each Phone connection the page holds open, by the name the pure piece's effects give it, with how to let go of it.
interface Held {
  readonly socket: WebSocket;
  readonly letGo: () => void;
}
const held = new Map<Connection, Held>();
// How to keep the recorder just started on each Phone connection, until the pure piece keeps it or lets it go.
const justStarted = new Map<Connection, () => void>();
// Where in the browser's own storage the page keeps its sign-in mark, and the mark that gets it back into its session.
const signInKey = "sign_in";
const markKey = "mark";
// The tab opened for Stripe's Checkout page as Buy was last tapped, or null when the browser opened none.
let checkoutTab: Window | null = null;
// Each Phone page ask of signing in, by the name the pure piece's effects give it.
const signInAsks = { account, sign_in: signInAsk, sign_out: signOut } as const;

function happen(happening: Happening): void {
  take(next(screen, happening));
}

function take(step: Step): void {
  const ending = step.screen.kind === "session_ended" && screen?.kind !== "session_ended";
  screen = step.screen;
  draw();
  if (ending) {
    happenToSignIn({ kind: "session_ended" });
  }
  for (const effect of step.effects) {
    perform(effect);
  }
}

function happenToSignIn(happening: SignInHappening): void {
  takeSignIn(nextSignIn(signIn, happening));
}

function takeSignIn(step: SignInStep): void {
  signIn = step.signIn;
  draw();
  for (const effect of step.effects) {
    switch (effect.kind) {
      case "ask_front_desk": {
        const ask = signInAsks[effect.ask];
        setTimeout(() => {
          void fetch(ask.path, { method: ask.method, headers: effect.headers })
            .then((response) => response.text())
            .then(
              (text) => happenToSignIn({ kind: "sign_in_answered", text }),
              () => happenToSignIn({ kind: "sign_in_unreached" }),
            );
        }, effect.after * 1000);
        break;
      }
      case "keep_sign_in":
        if (effect.mark === null) {
          localStorage.removeItem(signInKey);
        } else {
          localStorage.setItem(signInKey, effect.mark);
        }
        break;
      case "ask_buy":
        // Opened as the person taps, so the browser lets it open; the page, and any session, stays in this tab.
        checkoutTab = window.open("", "_blank");
        void fetch(buy.path, { method: buy.method, headers: effect.headers })
          .then((response) => response.text())
          .then(
            (text) => happenToSignIn({ kind: "buy_answered", text }),
            () => happenToSignIn({ kind: "buy_unreached" }),
          );
        break;
      case "ask_refund":
        void fetch(refund.path, { method: refund.method, headers: effect.headers })
          .then((response) => response.text())
          .then(
            (text) => happenToSignIn({ kind: "refund_answered", text }),
            () => happenToSignIn({ kind: "refund_unreached" }),
          );
        break;
      case "ask_delete_account":
        void fetch(deleteAccount.path, { method: deleteAccount.method, headers: effect.headers })
          .then((response) => response.text())
          .then(
            (text) => happenToSignIn({ kind: "delete_account_answered", text }),
            () => happenToSignIn({ kind: "delete_account_unreached" }),
          );
        break;
      case "open_checkout":
        if (checkoutTab === null) {
          window.location.assign(effect.address);
        } else {
          checkoutTab.location.assign(effect.address);
        }
        break;
      case "close_checkout":
        checkoutTab?.close();
        checkoutTab = null;
        break;
    }
  }
}

// Draws the screen and the sign-in, each as last taken; neither is drawn before both are.
function draw(): void {
  if (screen !== undefined && signIn !== undefined) {
    root.render(<Page screen={screen} signIn={signIn} />);
  }
}

function perform(effect: Effect): void {
  switch (effect.kind) {
    case "ask_groups": {
      const [ask, answered] =
        effect.ask === "groups"
          ? ([groups, "groups_answered"] as const)
          : ([makeGroup, "group_made_answered"] as const);
      void fetch(ask.path, { method: ask.method, headers: effect.headers })
        .then((response) => response.text())
        .then(
          (text) => happen({ kind: answered, text }),
          () => happen({ kind: "groups_unreached" }),
        );
      return;
    }
    case "start_session":
      void fetch(startSession.path, { method: startSession.method, headers: effect.headers })
        .then((response) => response.text())
        .then(
          (text) => happen({ kind: "front_desk_answered", text }),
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
    case "just_corrected_for":
      setTimeout(() => happen({ kind: "just_corrected_over", correction: effect.correction }), effect.seconds * 1000);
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
    case "ask_membership":
      void fetch(becomeAMember.path, { method: becomeAMember.method, headers: effect.headers })
        .then((response) => response.text())
        .then(
          (text) => happen({ kind: "membership_answered", text }),
          () => happen({ kind: "membership_unreached" }),
        );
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

function Page({ screen, signIn }: { readonly screen: Screen; readonly signIn: SignIn }) {
  switch (screen.kind) {
    case "start":
      return (
        <Choosing
          title="Start a session"
          speaks={screen.speaks}
          action={startAction(screen, signIn)}
          above={<SignInPart signIn={signIn} />}
        />
      );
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
    case "choosing_group":
      return <ChoosingAGroup groups={screen.groups} />;
    case "making_group":
    case "starting":
    case "joining":
      return (
        <main>
          <p role="status">Starting the session…</p>
        </main>
      );
    case "start_failed":
    case "session_lost":
      return (
        <Choosing
          title="Start a session"
          speaks={screen.speaks}
          action={startAction(screen, signIn)}
          why={screen.why}
          above={<SignInPart signIn={signIn} />}
        />
      );
    case "session_ended":
      return <Ended screen={screen} signIn={signIn} />;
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
          <SessionView screen={screen} tapped={(bubble) => happen({ kind: "bubble_tapped", bubble })} />
          <NamingCard screen={screen} />
          <Menu screen={screen} signIn={signIn} />
        </main>
      );
  }
}

// Start's choice of Group: each of the Account's Groups to start a session for, and a name to type to make a new one.
function ChoosingAGroup({ groups }: { readonly groups: readonly GroupShown[] | null }) {
  const [name, setName] = useState("");
  if (groups === null) {
    return (
      <main>
        <p role="status">Finding your Groups…</p>
      </main>
    );
  }
  return (
    <main className="column">
      <h1 className="title">Which Group is this session for?</h1>
      {groups.map((group) => (
        <button
          key={group.id}
          type="button"
          className="capsule plain"
          onClick={() => happen({ kind: "group_chosen", group: group.id })}
        >
          {group.name}
        </button>
      ))}
      <form
        className="name-form"
        onSubmit={(event) => {
          event.preventDefault();
          happen({ kind: "group_named", name });
        }}
      >
        <input
          aria-label="New Group's name"
          placeholder="New Group's name"
          value={name}
          onChange={(event) => setName(event.target.value)}
          className="grows"
        />
        <button type="submit" className="capsule">
          Make and start
        </button>
      </form>
      <button type="button" onClick={() => happen({ kind: "group_choice_closed" })}>
        Back
      </button>
    </main>
  );
}

interface Action {
  readonly label: string;
  readonly happening: () => Happening;
}

function startAction(screen: Screen, signIn: SignIn): Action {
  return {
    label: startLabel(screen),
    happening: () => ({ kind: "start_tapped", signInMark: signInMark(signIn) }),
  };
}

// Where the page offers to start a session: Google's sign-in button, or whom the page is signed in as and Sign out.
function SignInPart({ signIn }: { readonly signIn: SignIn }) {
  const shown = signInShown(signIn);
  switch (shown?.kind) {
    case undefined:
      return null;
    case "google_button":
      return <GoogleButton clientId={shown.googleClientId} />;
    case "signed_in":
      return (
        <div>
          <p className="signed-in-as">
            <span>Signed in as {shown.name}</span>
            <button type="button" onClick={() => happenToSignIn({ kind: "sign_out_tapped" })}>
              Sign out
            </button>
          </p>
          <p className="account-line">Credits: {shown.credits}</p>
          {shown.buys.length > 0 && (
            <details>
              <summary>Buy Credits</summary>
              <BuyOffers buys={shown.buys} buyNote={shown.buyNote} />
            </details>
          )}
          <details>
            <summary>Refund</summary>
            <p className="account-line">
              All your unused bought Credits go back to the card you paid with. Gifts are never refunded.{" "}
              <button type="button" onClick={() => happenToSignIn({ kind: "refund_tapped" })}>
                Refund
              </button>
            </p>
            {shown.refundNote !== null && <p className="account-line">{shown.refundNote}</p>}
          </details>
          {shown.history.length > 0 && (
            <details>
              <summary>History</summary>
              <ul className="history">
                {shown.history.map((line, at) => (
                  // The history is shown whole, newest first, so a line's place names it.
                  <li key={at}>{line}</li>
                ))}
              </ul>
            </details>
          )}
          {shown.receipts.length > 0 && (
            <details>
              <summary>Receipts</summary>
              {shown.receipts.map((receipt, at) => (
                // The Receipts are shown whole, newest first, so a Receipt's place names it.
                <Receipt key={at} receipt={receipt} />
              ))}
            </details>
          )}
          <details>
            <summary>Delete my Account</summary>
            <p className="account-line">
              Your unused bought Credits are refunded to the card you paid with, and you leave your Groups. A Group you
              are the last Member of is deleted with its voices. Your money history is kept without your name or email.
              If you are hosting a session, this happens when it ends.{" "}
              <button type="button" onClick={() => happenToSignIn({ kind: "delete_account_tapped" })}>
                Delete my Account
              </button>
            </p>
            {shown.deleteNote !== null && <p className="account-line">{shown.deleteNote}</p>}
          </details>
        </div>
      );
  }
}

// Each offer Buy makes, each with its own Buy, and why Buy last failed, if it did.
function BuyOffers({ buys, buyNote }: { readonly buys: readonly string[]; readonly buyNote: string | null }) {
  return (
    <>
      {buys.map((offer, place) => (
        <p key={offer} className="account-line">
          <button type="button" onClick={() => happenToSignIn({ kind: "buy_tapped", offer: place })}>
            Buy
          </button>{" "}
          {offer}
        </p>
      ))}
      {buyNote !== null && <p className="account-line">{buyNote}</p>}
    </>
  );
}

// Buy Credits' own panel in a session: the Host's Credits and each offer Buy makes them, paid in a tab of its own.
function BuyInSession({ signIn }: { readonly signIn: SignIn }) {
  const shown = signInShown(signIn);
  if (shown?.kind !== "signed_in") {
    return null;
  }
  return (
    <div className="menu-stack">
      <p className="menu-warning">Credits: {shown.credits}</p>
      {shown.buys.length === 0 ? (
        <p className="menu-warning">Buying Credits isn't open to your Account yet.</p>
      ) : (
        <BuyOffers buys={shown.buys} buyNote={shown.buyNote} />
      )}
    </div>
  );
}

// What of Google's sign-in script the page uses (developers.google.com/identity/gsi/web/reference/js-reference).
interface GoogleIdentity {
  readonly accounts: {
    readonly id: {
      initialize(options: { client_id: string; callback: (answer: { credential: string }) => void }): void;
      renderButton(parent: HTMLElement, options: { theme: "outline"; size: "large"; text: "signin_with" }): void;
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

// Google's own sign-in button for the client `clientId`, whose ID token comes back as google_signed_in.
function GoogleButton({ clientId }: { readonly clientId: string }) {
  const parent = useRef<HTMLDivElement>(null);
  useEffect(() => {
    void loadGoogle().then((google) => {
      google.accounts.id.initialize({
        client_id: clientId,
        callback: (answer) => happenToSignIn({ kind: "google_signed_in", idToken: answer.credential }),
      });
      if (parent.current !== null) {
        google.accounts.id.renderButton(parent.current, { theme: "outline", size: "large", text: "signin_with" });
      }
    });
  }, [clientId]);
  return <div ref={parent} />;
}

// The start-up bar: what the start is doing, and a bar filled as far as `filled`, from 0 to 1. It is redrawn as each
// answer comes, every 2 s, and slides between them.
function StartUpBar({ label, filled }: { readonly label: string; readonly filled: number }) {
  return (
    <main className="column">
      <p role="status" className="bar-label">
        {label}
      </p>
      <div
        role="progressbar"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(filled * 100)}
        className="bar"
      >
        {/* biome-ignore lint/style/noInlineStyles: only how far the bar is filled, known as the page runs. */}
        <div className="bar-filled" style={{ "--filled": `${filled * 100}%` } as CSSProperties} />
      </div>
    </main>
  );
}

// Every Target language a reader may say they speak, in the order offered, each with its name in its own script.
const speakChoices = Object.keys(targetLanguages).map((code) => ({ code, name: nameOf(code) }));

// The start and join screens: the Group's name, the "I speak" grid of every Target language, and Start or Join, which
// shows once a language is chosen.
function Choosing({
  title,
  speaks,
  action,
  why,
  above,
}: {
  readonly title: string;
  readonly speaks: string | null;
  readonly action: Action;
  readonly why?: string;
  readonly above?: ReactNode;
}) {
  return (
    <main className="column">
      {above}
      <h1 className="title">{title}</h1>
      <p className="group-name">{GROUP_NAME}</p>
      {why === undefined ? null : <p role="alert">{why}</p>}
      <p className="section-label">I speak</p>
      <div className="choices">
        {speakChoices.map(({ code, name }) => (
          <button
            key={code}
            type="button"
            aria-pressed={code === speaks}
            onClick={() => happen({ kind: "speaks_chosen", language: code })}
            className="choice"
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

// One Receipt, its lines as sent.
function Receipt({ receipt }: { readonly receipt: string }) {
  return <p className="receipt">{receipt}</p>;
}

// The session has ended: one line saying so, the captions gone, and on the Host's page its Receipt and a capsule Start.
function Ended({
  screen,
  signIn,
}: {
  readonly screen: Extract<Screen, { readonly kind: "session_ended" }>;
  readonly signIn: SignIn;
}) {
  return (
    <main className="ended">
      <p role="status" className="ended-title">
        This session has ended
      </p>
      <p className="secondary">{GROUP_NAME}</p>
      {screen.hosted ? <LatestReceipt signIn={signIn} /> : null}
      {screen.hosted ? (
        <button type="button" onClick={() => happen(startAction(screen, signIn).happening())} className="capsule wide">
          {startAction(screen, signIn).label}
        </button>
      ) : null}
    </main>
  );
}

// The Receipt of the session the Host's page was in, the newest of its Account's, once the Front desk has kept it.
function LatestReceipt({ signIn }: { readonly signIn: SignIn }) {
  const shown = signInShown(signIn);
  const receipt = shown?.kind === "signed_in" ? shown.receipts[0] : undefined;
  return receipt === undefined ? null : <Receipt receipt={receipt} />;
}

// The Host's first Bubble: the Invite link's QR code and Share link. It scrolls away like any other; a Guest's page
// shows none.
function InviteBubble({ link }: { readonly link: string | null }) {
  if (link === null) {
    return null;
  }
  return (
    <div className="invite-bubble">
      <QrCode link={link} in="bubble" />
      <div className="invite-words">
        <div className="strong">{INVITE_BUBBLE.title}</div>
        <p className="invite-hint">{INVITE_BUBBLE.hint}</p>
        <ShareLinkButton link={link} in="bubble" />
        <p className="invite-note">{INVITE_BUBBLE.note}</p>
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
      <button type="button" aria-label="Close" className="frosted" onClick={() => happen({ kind: "naming_closed" })} />
      <form
        className="naming-card"
        // biome-ignore lint/style/noInlineStyles: only where the keyboard leaves the screen shown, known as the page runs.
        style={{ "--shown-top": `${shown.top}px`, "--shown-height": `${shown.height}px` } as CSSProperties}
        onSubmit={(event) => {
          event.preventDefault();
          happen({ kind: "name_saved", name: String(new FormData(event.currentTarget).get("name") ?? "") });
        }}
      >
        <div className="naming-who">{card.who} said</div>
        <div className="naming-said">
          “<Words words={card.said} />”
        </div>
        <label className="naming-ask" htmlFor="voice-name">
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
          className="text-box"
        />
        <button type="submit" className="save">
          Save
        </button>
      </form>
    </>
  );
}

// The one menu button, floating at the top right over the captions, ringed while the mic is on. Tapped, it grows into
// its panel from its own corner, keeping its round corners, its ≡ turned × in the same spot.
function Menu({
  screen,
  signIn,
}: {
  readonly screen: Extract<Screen, { readonly kind: "in_session" }>;
  readonly signIn: SignIn;
}) {
  const recording = screen.recorder.kind === "recording" ? " recording" : "";
  const toggle = (
    <button
      type="button"
      aria-label={screen.menu === "closed" ? "Menu" : "Close menu"}
      aria-expanded={screen.menu !== "closed"}
      onClick={() => happen({ kind: "menu_tapped" })}
      className="menu-button"
    >
      {screen.menu === "closed" ? "≡" : "×"}
    </button>
  );
  if (screen.menu === "closed") {
    return <div className={`menu${recording}`}>{toggle}</div>;
  }
  const back = screen.menu !== "items";
  return (
    <div className={`menu open${recording}`}>
      <div className={back ? "menu-head with-back" : "menu-head"}>
        {back ? (
          <button
            type="button"
            aria-label="Back"
            onClick={() => happen({ kind: "menu_back_tapped" })}
            className="menu-button back"
          >
            ‹
          </button>
        ) : null}
        <strong className="menu-title">{menuTitle(screen)}</strong>
        {toggle}
      </div>
      <div className="menu-body">
        <MenuPanel screen={screen} signIn={signIn} />
      </div>
    </div>
  );
}

// What the open menu shows below its title: its items, or one item's own panel.
function MenuPanel({
  screen,
  signIn,
}: {
  readonly screen: Extract<Screen, { readonly kind: "in_session" }>;
  readonly signIn: SignIn;
}) {
  switch (screen.menu) {
    case "closed":
      return null;
    case "items":
      return (
        <>
          <p className="menu-about">{aboutSession(screen)}</p>
          {menuItems(screen).map(({ item, label, value, look }) =>
            look === "ends" ? (
              <button
                key={item}
                type="button"
                onClick={() => happen({ kind: "menu_item_tapped", item })}
                className="row ends"
              >
                {label}
              </button>
            ) : (
              <button
                key={item}
                type="button"
                onClick={() => happen({ kind: "menu_item_tapped", item })}
                className="row"
              >
                <span className="row-label">{label}</span>
                {value === null ? null : <span className="secondary">{value}</span>}
                {look === "opens" ? <span className="row-opens">›</span> : null}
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
        <div className="menu-invite">
          <QrCode link={link} in="menu" />
          <p className="menu-invite-hint">Point a phone’s camera here</p>
          <ShareLinkButton link={link} in="menu" />
          <CopyLinkButton label={copyLinkLabel(screen)} copy={() => happen({ kind: "copy_link_tapped", link })} />
        </div>
      );
    }
    case "end_session":
      return (
        <div className="menu-stack">
          <p className="menu-warning">Captions stop on every phone.</p>
          <button type="button" onClick={() => happen({ kind: "end_confirmed" })} className="capsule wide danger">
            End for everyone
          </button>
          <button type="button" onClick={() => happen({ kind: "menu_back_tapped" })} className="capsule plain wide">
            Cancel
          </button>
        </div>
      );
    case "buy_credits":
      return <BuyInSession signIn={signIn} />;
    case "become_member":
      return <BecomeAMember screen={screen} signIn={signIn} />;
    case "i_speak":
      return (
        <>
          {speakChoices.map(({ code, name }) => (
            <button
              key={code}
              type="button"
              aria-pressed={code === screen.speaks}
              onClick={() => happen({ kind: "speaks_chosen", language: code })}
              className="row"
            >
              <span className="row-label">{name}</span>
              {code === screen.speaks ? <span className="row-check">✓</span> : null}
            </button>
          ))}
        </>
      );
  }
}

// Become a member's own panel: the offer, or why it was refused, with Google's button while signed out, else Join; or
// that it is joining, or a Member now.
function BecomeAMember({
  screen,
  signIn,
}: {
  readonly screen: Extract<Screen, { readonly kind: "in_session" }>;
  readonly signIn: SignIn;
}) {
  const shown = membershipShown(screen);
  if (shown === null) {
    return null;
  }
  const mark = signInMark(signIn);
  const asks = shown.kind === "offered" || shown.kind === "refused";
  return (
    <div className="menu-stack">
      <p className="menu-warning">{shown.text}</p>
      {!asks ? null : mark === null ? (
        <SignInPart signIn={signIn} />
      ) : (
        <button
          type="button"
          onClick={() => happen({ kind: "become_member_tapped", signInMark: mark })}
          className="capsule wide"
        >
          Join
        </button>
      )}
    </div>
  );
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

takeSignIn(signInOpened(localStorage.getItem(signInKey)));
take(opened(window.location.href, navigator.languages, localStorage.getItem(markKey)));

// The page's own clock, in seconds: one that never goes back, read the same way for every message the page sends.
function pageClock(): number {
  return performance.now() / 1000;
}

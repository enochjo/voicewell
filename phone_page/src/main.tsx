// The Phone page's thin runner: it does what the pure piece decides and draws the screen it gives, deciding nothing
// itself (CODING_STANDARDS.md, functional core, imperative shell). It hands on what arrives as it was received, and
// sends what the pure piece gives as it is.
/// <reference types="vite/client" />
import { type ReactNode, useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  BecomeMemberIcon,
  BuyIcon,
  CloseIcon,
  CreditsIcon,
  GroupIcon,
  InviteIcon,
  LanguageIcon,
  MicIcon,
  ReceiptIcon,
  RefundIcon,
  SignOutIcon,
  TrashIcon,
} from "./icons";
import { InviteCard, InviteContent } from "./inviting";
import { Menu as MenuShown } from "./menu";
import { NamingForm, SpeaksPanel, SpeaksRows } from "./panels";
import {
  Calm,
  DangerButton,
  MainButton,
  Panel,
  QuietButton,
  Row,
  Rows,
  ScreenTitle,
  StartupBar,
  TextField,
} from "./parts";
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
import {
  aboutSession,
  type Connection,
  copyLinkLabel,
  type Effect,
  endedShown,
  endSessionLine,
  groupChoice,
  type Happening,
  inviteBubbleShown,
  invitedShown,
  inviteShown,
  keptMenuPlace,
  type Menu,
  type MenuHappening,
  type MenuPlace,
  type MenuRow,
  membershipShown,
  menuOpenAt,
  menuRows,
  menuTitle,
  namingCard,
  next,
  nextMenu,
  nextSignIn,
  opened,
  type ReceiptLine,
  readMenuPlace,
  receiptLines,
  type Screen,
  type SignIn,
  type SignInHappening,
  type SignInStep,
  type Step,
  signInMark,
  signInOpened,
  signInShown,
  startShown,
  startTapped,
  WORDS,
  waitingShown,
} from "./pure_piece";
// Vite's build bundles the worklet into a file of its own and gives its address. Only the build: Vite's dev server
// would add an importScripts call to it, which a worklet doesn't have, so the page is always built (run-on-the-mac).
import recorderWorkletAddress from "./recorder_worklet.ts?worker&url";
import { SessionView } from "./session_view";
import { tokenNumber } from "./token_values";
import "./page.css";

const root = createRoot(document.getElementById("page") as HTMLElement);
let screen: Screen;
let signIn: SignIn;
let menu: Menu = "closed";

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
// Where it keeps the Group and I speak of the last start, for Start to offer next time.
const startKey = "start";
// Where it keeps where the reader docked the menu button, and the place kept when the page opened.
const menuPlaceKey = "menu_button";
const menuPlaceKept = readMenuPlace(localStorage.getItem(menuPlaceKey));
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

function happenToMenu(happening: MenuHappening): void {
  const step = nextMenu(menu, happening);
  menu = step.menu;
  draw();
  if (step.happening !== null) {
    happen(step.happening);
  }
  if (step.signInHappening !== null) {
    happenToSignIn(step.signInHappening);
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
      case "ask_groups": {
        const [ask, answered] =
          effect.ask === "groups"
            ? ([groups, "groups_answered"] as const)
            : ([makeGroup, "group_made_answered"] as const);
        void fetch(ask.path, { method: ask.method, headers: effect.headers })
          .then((response) => response.text())
          .then(
            (text) => happenToSignIn({ kind: answered, text }),
            () => happenToSignIn({ kind: "groups_unreached" }),
          );
        break;
      }
    }
  }
}

// Draws the screen, the sign-in and the menu, each as last taken; nothing is drawn before the screen and sign-in are.
function draw(): void {
  if (screen !== undefined && signIn !== undefined) {
    root.render(
      <>
        <Page screen={screen} signIn={signIn} />
        <PageMenu screen={screen} signIn={signIn} menu={menu} />
      </>,
    );
  }
}

function perform(effect: Effect): void {
  switch (effect.kind) {
    case "keep_start":
      localStorage.setItem(startKey, effect.kept);
      return;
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
    case "end_start":
      setTimeout(() => {
        void fetch(endStart.path, { method: endStart.method, headers: effect.headers })
          .then((response) => response.text())
          .then(
            (text) => happen({ kind: "start_end_answered", text, headers: effect.headers }),
            () => happen({ kind: "start_end_unreached", headers: effect.headers }),
          );
      }, effect.after * 1000);
      return;
    case "ask_receipt":
      setTimeout(() => {
        void fetch(sessionReceipt.path, { method: sessionReceipt.method, headers: effect.headers })
          .then((response) => response.text())
          .then(
            (text) => happen({ kind: "receipt_answered", text, headers: effect.headers }),
            () => happen({ kind: "receipt_unreached", headers: effect.headers }),
          );
      }, effect.after * 1000);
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
      return <Start screen={screen} signIn={signIn} />;
    // Waiting, inside the session: the Host's Invite card, then the start-up bar where the first Bubble will appear.
    case "starting":
    case "starting_up":
    case "joining":
      return (
        <main className="session">
          <ol className="feed">
            <SessionInvite screen={screen} />
            <Waiting screen={screen} />
          </ol>
        </main>
      );
    case "session_ended":
      return <Ended screen={screen} signIn={signIn} />;
    case "in_session":
      if (invitedShown(screen) !== null) {
        return <Invited screen={screen} />;
      }
      return (
        <main className="session">
          <SessionView
            screen={screen}
            tapped={(bubble, from) => {
              namingFrom = from;
              happen({ kind: "bubble_tapped", bubble });
            }}
            glides
            first={
              <>
                <SessionInvite screen={screen} />
                <Waiting screen={screen} />
              </>
            }
          />
          <NamingCard screen={screen} />
        </main>
      );
  }
}

// Start. Signed out: what Voicewell does, and Continue with Google. Signed in: the Group and I speak rows, each
// growing its own panel, and Start session. Either way, any problem as a calm message above.
function Start({
  screen,
  signIn,
}: {
  readonly screen: Extract<Screen, { readonly kind: "start" }>;
  readonly signIn: SignIn;
}) {
  const [panel, setPanel] = useState<{ readonly asks: "group" | "speaks"; readonly from: HTMLElement } | null>(null);
  const shown = startShown(screen, signIn);
  if (shown === null) {
    return <main className="start" />;
  }
  const problem = shown.problem === null ? null : <Calm>{shown.problem}</Calm>;
  if (shown.kind === "signed_out") {
    return (
      <main className="start">
        <ScreenTitle>{shown.title}</ScreenTitle>
        <Calm>{shown.line}</Calm>
        {problem}
        <GoogleButton clientId={shown.googleClientId} />
      </main>
    );
  }
  return (
    <main className="start">
      <ScreenTitle>{shown.title}</ScreenTitle>
      {problem}
      <Rows>
        <Row
          icon={<GroupIcon />}
          label={WORDS.group}
          {...(shown.group === null ? {} : { value: shown.group })}
          end="opens"
          onClick={(from) => {
            happenToSignIn({ kind: "group_row_tapped" });
            setPanel({ asks: "group", from });
          }}
        />
        <Row
          icon={<LanguageIcon />}
          label={WORDS.iSpeak}
          {...(shown.speaks === null ? {} : { value: shown.speaks })}
          end="opens"
          onClick={(from) => setPanel({ asks: "speaks", from })}
        />
      </Rows>
      <MainButton onClick={() => happen(startTapped(signIn, pageClock()))}>{shown.start}</MainButton>
      {panel === null ? null : (
        <Panel from={panel.from} closed={() => setPanel(null)}>
          {(close) =>
            panel.asks === "group" ? (
              <GroupPanel signIn={signIn} close={close} />
            ) : (
              <SpeaksPanel speaks={screen.speaks} chose={(language) => speaksChosen(language, close)} />
            )
          }
        </Panel>
      )}
    </main>
  );
}

// I speak chosen on a panel grown from an I speak row: the page speaks `language`, and the panel closes.
function speaksChosen(language: string, close: () => void): void {
  happen({ kind: "speaks_chosen", language });
  close();
}

// Start's Group panel: the Account's Groups, the chosen one ticked, ending in New Group, which turns it into the New
// Group form; an Account with none opens straight to the form.
function GroupPanel({ signIn, close }: { readonly signIn: SignIn; readonly close: () => void }) {
  const choice = groupChoice(signIn);
  const [making, setMaking] = useState(choice.making);
  if (making) {
    return (
      <form
        className="panel-stack"
        onSubmit={(event) => {
          event.preventDefault();
          happenToSignIn({ kind: "group_named", name: String(new FormData(event.currentTarget).get("name") ?? "") });
          close();
        }}
      >
        <p className="panel-title">{WORDS.newGroup}</p>
        <TextField placeholder={WORDS.groupName} name="name" autoCapitalize="words" />
        <MainButton>{WORDS.makeGroup}</MainButton>
      </form>
    );
  }
  return (
    <div className="panel-stack">
      <p className="panel-title">{WORDS.group}</p>
      {choice.groups === null ? (
        <Calm>{WORDS.findingGroups}</Calm>
      ) : (
        <Rows>
          {choice.groups.map((group) => (
            <Row
              key={group.id}
              label={group.name}
              end={group.chosen ? "chosen" : undefined}
              onClick={() => {
                happenToSignIn({ kind: "group_chosen", group: { id: group.id, name: group.name } });
                close();
              }}
            />
          ))}
          <Row label={WORDS.newGroup} look="action" onClick={() => setMaking(true)} />
        </Rows>
      )}
    </div>
  );
}

// Google's sign-in button where a Guest is asked to sign in; nothing once signed in, or while the page waits.
function SignInPart({ signIn }: { readonly signIn: SignIn }) {
  const shown = signInShown(signIn);
  return shown?.kind === "google_button" ? <GoogleButton clientId={shown.googleClientId} /> : null;
}

// What of Google's sign-in script the page uses (developers.google.com/identity/gsi/web/reference/js-reference).
interface GoogleIdentity {
  readonly accounts: {
    readonly id: {
      initialize(options: { client_id: string; callback: (answer: { credential: string }) => void }): void;
      renderButton(
        parent: HTMLElement,
        options: {
          theme: "outline" | "filled_black";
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

// Google's own sign-in button for the client `clientId`, whose ID token comes back as google_signed_in: Continue with
// Google, as wide as the page allows (Google's widest is 400px), dark on a dark phone.
function GoogleButton({ clientId }: { readonly clientId: string }) {
  const parent = useRef<HTMLDivElement>(null);
  useEffect(() => {
    void loadGoogle().then((google) => {
      google.accounts.id.initialize({
        client_id: clientId,
        callback: (answer) => happenToSignIn({ kind: "google_signed_in", idToken: answer.credential }),
      });
      if (parent.current !== null) {
        google.accounts.id.renderButton(parent.current, {
          theme: window.matchMedia("(prefers-color-scheme: dark)").matches ? "filled_black" : "outline",
          size: "large",
          text: "continue_with",
          shape: "rectangular",
          width: Math.min(parent.current.clientWidth, 400),
        });
      }
    });
  }, [clientId]);
  return <div ref={parent} className="google-button" />;
}

// The Waiting part on `screen`, if any: the start-up bar spanning the page, redrawn every --bar-step as it fills, which
// its width slides over; once ready, Start session, whose tap starts the session and the mic.
function Waiting({ screen }: { readonly screen: Screen }) {
  const [, redrawn] = useState(0);
  const waiting = waitingShown(screen, pageClock());
  const filling = waiting !== null && !waiting.ready;
  useEffect(() => {
    if (!filling) {
      return;
    }
    const every = tokenNumber(document.documentElement, "--bar-step");
    const redrawing = setInterval(() => redrawn((times) => times + 1), every);
    return () => clearInterval(redrawing);
  }, [filling]);
  if (waiting === null) {
    return null;
  }
  return (
    <li className="waiting">
      <StartupBar
        words={waiting.words}
        filled={waiting.filled}
        ready={waiting.ready}
        onTap={() => happen({ kind: "record_tapped" })}
      />
    </li>
  );
}

// You're invited: a Guest's way into a running session. Its title, a calm line, the I speak row, growing its own
// panel, and Join, which joins and starts the mic.
function Invited({ screen }: { readonly screen: Extract<Screen, { readonly kind: "in_session" }> }) {
  const [from, setFrom] = useState<HTMLElement | null>(null);
  const shown = invitedShown(screen);
  if (shown === null) {
    return null;
  }
  return (
    <main className="start">
      <ScreenTitle>{shown.title}</ScreenTitle>
      <Calm>{shown.line}</Calm>
      <Rows>
        <Row
          icon={<LanguageIcon />}
          label={WORDS.iSpeak}
          {...(shown.speaks === null ? {} : { value: shown.speaks })}
          end="opens"
          onClick={setFrom}
        />
      </Rows>
      <MainButton onClick={() => happen({ kind: "join_tapped" })}>{shown.join}</MainButton>
      {from === null ? null : (
        <Panel from={from} closed={() => setFrom(null)}>
          {(close) => <SpeaksPanel speaks={screen.speaks} chose={(language) => speaksChosen(language, close)} />}
        </Panel>
      )}
    </main>
  );
}

// One Receipt, a short line per figure, its total bold.
function ReceiptLines({ receipt }: { readonly receipt: readonly ReceiptLine[] }) {
  return (
    <>
      {receipt.map((line) =>
        line.kind === "note" ? (
          <Row key={line.label} label={line.label} />
        ) : (
          <Row
            key={line.label}
            label={line.label}
            value={line.value}
            {...(line.kind === "total" ? { look: "total" } : {})}
          />
        ),
      )}
    </>
  );
}

// Ended. The Host's: what this session cost and the Credits left, then its whole Receipt, folded, then Start another
// session. A Guest's: that it has ended, and Become a member unless the Guest is a Member already.
function Ended({
  screen,
  signIn,
}: {
  readonly screen: Extract<Screen, { readonly kind: "session_ended" }>;
  readonly signIn: SignIn;
}) {
  const [unfolded, setUnfolded] = useState(false);
  const shown = endedShown(screen);
  if (shown.kind === "guest") {
    return (
      <main className="ended" role="status">
        <ScreenTitle>{shown.title}</ScreenTitle>
        {shown.line === null ? null : <Calm>{shown.line}</Calm>}
        {shown.becomeMember ? <EndedBecomeMember screen={screen} signIn={signIn} /> : null}
      </main>
    );
  }
  return (
    <main className="ended" role="status">
      <ScreenTitle>{shown.title}</ScreenTitle>
      {shown.receipt === null ? null : (
        <>
          <Rows>
            <Row icon={<ReceiptIcon />} label={WORDS.sessionCost} value={shown.receipt.cost} />
            <Row icon={<CreditsIcon />} label={WORDS.creditsLeft} value={shown.receipt.creditsLeft} />
          </Rows>
          <Rows>
            <Row label={WORDS.receipt} end={unfolded ? "unfolded" : "folded"} onClick={() => setUnfolded(!unfolded)} />
            {unfolded ? <ReceiptLines receipt={shown.receipt.lines} /> : null}
          </Rows>
        </>
      )}
      <MainButton onClick={() => happen(startTapped(signIn, pageClock()))}>{shown.start}</MainButton>
    </main>
  );
}

// Become a member on a Guest's Ended: the offer, or why it was refused, with Google's button while signed out, else
// Become a member; or that it is joining, or a Member now.
function EndedBecomeMember({
  screen,
  signIn,
}: {
  readonly screen: Extract<Screen, { readonly kind: "session_ended" }>;
  readonly signIn: SignIn;
}) {
  const shown = membershipShown(screen);
  if (shown === null) {
    return null;
  }
  const mark = signInMark(signIn);
  const asks = shown.kind === "offered" || shown.kind === "refused";
  return (
    <>
      <Calm>{shown.text}</Calm>
      {!asks ? null : mark === null ? (
        <SignInPart signIn={signIn} />
      ) : (
        <MainButton
          icon={<BecomeMemberIcon />}
          onClick={() => happen({ kind: "become_member_tapped", signInMark: mark })}
        >
          {WORDS.becomeMember}
        </MainButton>
      )}
    </>
  );
}

// The Host's Invite card, first in the feed, while waiting too, copying the Invite link as the menu's Copy link does;
// none on a Guest's page.
function SessionInvite({ screen }: { readonly screen: Screen }) {
  const link = inviteBubbleShown(screen, window.location.href);
  return (
    <InviteCard
      link={link}
      copyLabel={copyLinkLabel(screen)}
      copy={() => (link === null ? undefined : happen({ kind: "copy_link_tapped", link }))}
    />
  );
}

// The Bubble last tapped, which the naming card grows from and snaps back onto.
let namingFrom: HTMLElement | null = null;

// The naming card, grown from the tapped Bubble; the name saved, if any, is told once it has snapped back.
function NamingCard({ screen }: { readonly screen: Extract<Screen, { readonly kind: "in_session" }> }) {
  const card = namingCard(screen);
  const saved = useRef<string | null>(null);
  if (card === null || namingFrom === null) {
    return null;
  }
  return (
    <Panel
      key={screen.naming?.id}
      from={namingFrom}
      closed={() =>
        happen(saved.current === null ? { kind: "naming_closed" } : { kind: "name_saved", name: saved.current })
      }
    >
      {(close) => (
        <NamingForm
          said={card.said.join(" ")}
          saved={(name) => {
            saved.current = name;
            close();
          }}
        />
      )}
    </Panel>
  );
}

// The one menu, on every place: its button, ringed while the mic is on, grown into the rows the place offers or one
// row's own panel.
function PageMenu({ screen, signIn, menu }: { readonly screen: Screen; readonly signIn: SignIn; readonly menu: Menu }) {
  const at = menuOpenAt(screen, signIn, menu);
  return (
    <MenuShown
      open={at !== "closed"}
      recording={screen.kind === "in_session" && screen.recorder.kind === "recording"}
      kept={menuPlaceKept}
      keep={keepMenuPlace}
      title={menuTitle(screen, signIn, menu)}
      back={at === "closed" || at === "rows" ? null : backInMenu}
      tapped={tappedMenu}
      left={leftMenu}
    >
      <MenuOpen screen={screen} signIn={signIn} at={at} />
    </MenuShown>
  );
}

const tappedMenu = () => happenToMenu({ kind: "menu_tapped" });
const keepMenuPlace = (place: MenuPlace) => localStorage.setItem(menuPlaceKey, keptMenuPlace(place));
const leftMenu = () => happenToMenu({ kind: "menu_left" });
const backInMenu = () => happenToMenu({ kind: "menu_back_tapped" });

// Each row's icon: every row of the menu has one.
const ROW_ICONS: { readonly [Shown in MenuRow]: () => ReactNode } = {
  i_speak: LanguageIcon,
  mic: MicIcon,
  invite_people: InviteIcon,
  become_member: GroupIcon,
  end_session: CloseIcon,
  credits: CreditsIcon,
  buy_credits: BuyIcon,
  receipts: ReceiptIcon,
  refund: RefundIcon,
  sign_out: SignOutIcon,
  delete_account: TrashIcon,
};

// What the open menu shows: the rows the place offers, the session's over the Account's, or a calm line if none; or
// one row's own panel.
function MenuOpen({ screen, signIn, at }: { readonly screen: Screen; readonly signIn: SignIn; readonly at: Menu }) {
  const shown = signInShown(signIn);
  const account = shown?.kind === "signed_in" ? shown : null;
  switch (at) {
    case "closed":
    case "rows": {
      const { session, account: accountRows, calm } = menuRows(screen, signIn);
      return (
        <>
          {screen.kind === "in_session" && session.length > 0 ? <Calm>{aboutSession(screen)}</Calm> : null}
          {[session, accountRows].map((rows) =>
            rows.length === 0 ? null : (
              <Rows key={rows[0]?.row}>
                {rows.map(({ row, label, value, end, danger }) => {
                  const Icon = ROW_ICONS[row];
                  return (
                    <Row
                      key={row}
                      icon={<Icon />}
                      label={label}
                      {...(value === null ? {} : { value })}
                      end={end ?? undefined}
                      {...(danger ? { look: "danger" } : {})}
                      onClick={() => happenToMenu({ kind: "menu_row_tapped", row })}
                    />
                  );
                })}
              </Rows>
            ),
          )}
          {calm === null ? null : <Calm>{calm}</Calm>}
        </>
      );
    }
    case "i_speak":
      return screen.kind !== "in_session" ? null : (
        <SpeaksRows
          speaks={screen.speaks}
          chose={(language) => happenToMenu({ kind: "menu_language_chosen", language })}
        />
      );
    case "invite_people": {
      const link = inviteShown(screen, window.location.href);
      if (link === null) {
        return null;
      }
      return (
        <div className="menu-invite">
          <InviteContent
            link={link}
            copyLabel={copyLinkLabel(screen)}
            copy={() => happen({ kind: "copy_link_tapped", link })}
          />
        </div>
      );
    }
    case "end_session":
      return (
        <>
          <Calm>{endSessionLine(screen)}</Calm>
          <DangerButton onClick={() => happenToMenu({ kind: "menu_end_confirmed" })}>
            {WORDS.endForEveryone}
          </DangerButton>
          <QuietButton onClick={backInMenu}>{WORDS.cancel}</QuietButton>
        </>
      );
    case "become_member":
      return screen.kind !== "in_session" ? null : <BecomeAMember screen={screen} signIn={signIn} />;
    case "credits":
      return account === null ? null : (
        <>
          <Calm>You have {account.credits}.</Calm>
          {account.history.length === 0 ? null : (
            <Rows>
              {account.history.map((line, place) => (
                // The history is shown whole, newest first, so a line's place names it.
                <Row key={place} label={line} />
              ))}
            </Rows>
          )}
        </>
      );
    case "buy_credits":
      return account === null ? null : (
        <>
          <Calm>
            You have {account.credits}.{" "}
            {account.buys.length === 0
              ? "Buying Credits isn't open to your Account yet."
              : "Each offer opens its payment in a tab of its own."}
          </Calm>
          {account.buys.length === 0 ? null : (
            <Rows>
              {account.buys.map((offer, place) => (
                <Row
                  key={offer}
                  label={offer}
                  end="opens"
                  onClick={() => happenToSignIn({ kind: "buy_tapped", offer: place })}
                />
              ))}
            </Rows>
          )}
          {account.buyNote === null ? null : <Calm>{account.buyNote}</Calm>}
        </>
      );
    case "receipts":
      return account === null ? null : account.receipts.length === 0 ? (
        <Calm>{WORDS.noReceipts}</Calm>
      ) : (
        <>
          {account.receipts.map((receipt, place) => (
            // The Receipts are shown whole, newest first, so a Receipt's place names it.
            <Rows key={place}>
              <ReceiptLines receipt={receiptLines(receipt)} />
            </Rows>
          ))}
        </>
      );
    case "refund":
      return account === null ? null : (
        <>
          <Calm>{WORDS.refundLine}</Calm>
          <MainButton onClick={() => happenToSignIn({ kind: "refund_tapped" })}>{WORDS.refund}</MainButton>
          {account.refundNote === null ? null : <Calm>{account.refundNote}</Calm>}
        </>
      );
    case "delete_account":
      return account === null ? null : (
        <>
          <Calm>{WORDS.deleteLine}</Calm>
          <DangerButton onClick={() => happenToSignIn({ kind: "delete_account_tapped" })}>
            {WORDS.deleteAccount}
          </DangerButton>
          <QuietButton onClick={backInMenu}>{WORDS.cancel}</QuietButton>
          {account.deleteNote === null ? null : <Calm>{account.deleteNote}</Calm>}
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
    <>
      <Calm>{shown.text}</Calm>
      {!asks ? null : mark === null ? (
        <SignInPart signIn={signIn} />
      ) : (
        <MainButton onClick={() => happen({ kind: "become_member_tapped", signInMark: mark })}>{WORDS.join}</MainButton>
      )}
    </>
  );
}

takeSignIn(signInOpened(localStorage.getItem(signInKey), localStorage.getItem(startKey)));
take(opened(window.location.href, navigator.languages, localStorage.getItem(markKey), localStorage.getItem(startKey)));

// The page's own clock, in seconds: one that never goes back, read the same way for every message the page sends.
function pageClock(): number {
  return performance.now() / 1000;
}

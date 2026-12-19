// The specimen page, hidden at /specimen.html and linked from nowhere: every design token and every component the
// Phone page draws with, once in light and once in dark, for the owner to review on a phone.
/// <reference types="vite/client" />
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  BuyIcon,
  CloseIcon,
  CreditsIcon,
  EVERY_ICON,
  GroupIcon,
  InviteIcon,
  LanguageIcon,
  MicIcon,
  PersonIcon,
  ReceiptIcon,
  RefundIcon,
  SignOutIcon,
  TrashIcon,
} from "./icons";
import { InviteCard } from "./inviting";
import { docked, firstPlace, MenuShape, type Point, type Room, roomIn } from "./menu";
import { NamingForm, SpeaksPanel } from "./panels";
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
import { GROUP_NAME, nameOf, next, opened, type Screen } from "./pure_piece";
import { SessionView } from "./session_view";
import tokensText from "./tokens.css?raw";
import "./page.css";
import "./specimen.css";

// One section of tokens.css's first rule: its comment's title, then each token's name and value as written.
interface Section {
  readonly title: string;
  readonly tokens: readonly { readonly name: string; readonly value: string }[];
}

// The sections of tokens.css's first rule, its light values, in order; the dark ones are the same tokens, shown dark.
function sections(text: string): readonly Section[] {
  const rule = text.slice(text.indexOf("{", text.indexOf(":root")), text.indexOf("\n}\n"));
  const found: { title: string; tokens: { name: string; value: string }[] }[] = [];
  for (const part of rule.matchAll(/\/\*\s*([\s\S]*?)\s*\*\/|(--[\w-]+):\s*([\s\S]*?);/g)) {
    if (part[1] !== undefined) {
      found.push({ title: (part[1].replace(/^\*\s*/, "").split(/\n|, |\. /)[0] ?? "").trim(), tokens: [] });
    } else if (part[2] !== undefined && part[3] !== undefined) {
      found.at(-1)?.tokens.push({ name: part[2], value: part[3].replace(/\s+/g, " ") });
    }
  }
  return found.filter((section) => section.tokens.length > 0);
}

// A sample session as a Guest's page sees it, made by the pure piece from messages as the session sends them: eight
// Voices, each in its Speaker colour, Final and Partial words, the Speaking cue, words heard beneath a translation, a
// Bubble not translated, one just corrected, and a note among them.
function sampleSession(): Extract<Screen, { readonly kind: "in_session" }> {
  const invite = "https://voicewell.test/#session_address=https%3A%2F%2Fsession.voicewell.test&invite=invite-1";
  let screen = opened(invite, ["en-GB"]).screen;
  const arrives = (message: object) => {
    screen = next(screen, { kind: "message_arrived", text: JSON.stringify(message) }).screen;
  };
  // The Front desk sends the Guest's page in, and the session lets it in.
  screen = next(screen, {
    kind: "progress_answered",
    text: JSON.stringify({
      kind: "guest_way_in",
      session_address: "https://session.voicewell.test",
      invite: "invite-1",
    }),
    at: 0,
  }).screen;
  arrives({ kind: "guests_phone", audio_path: "/phone/audio?key=specimen" });
  screen = next(screen, { kind: "join_tapped" }).screen;
  const bubble = (id: number, voice: number, translated: string, more: object = {}) =>
    arrives({
      kind: "bubble",
      id,
      voice,
      translated: translated.split(" "),
      spoken: [],
      heard: [],
      speaking: false,
      not_translated: false,
      ...more,
    });
  const names = ["Ana", "Ben", "Chloé", "Dev", "Eun-ji", "Farid", "Grace", "Hiro"];
  names.forEach((name, at) => {
    arrives({ kind: "voice_named", voice: at + 1, name });
  });
  bubble(0, 1, "Shall we start with last month's numbers?");
  bubble(1, 2, "Yes, and then the plan for spring.", { heard: ["네,", "그리고", "봄", "계획도요."] });
  arrives({ kind: "credits_running_low" });
  bubble(2, 3, "Je peux partager", { not_translated: true });
  bubble(3, 4, "Sales were up", { spoken: ["about", "twelve", "percent"] });
  bubble(4, 5, "", { translated: [], speaking: true });
  bubble(5, 6, "The new shop opens in April.");
  bubble(6, 7, "Then we need more staff by March.");
  bubble(7, 8, "I can start interviews next week.");
  bubble(8, 0, "Did anyone", { spoken: ["bring", "the", "slides"] });
  arrives({ kind: "corrected", lines: [], bubbles: [5] });
  if (screen.kind !== "in_session") {
    throw new Error(`The specimen's sample session shows ${screen.kind}`);
  }
  return screen;
}

// The sample session as it was before anyone spoke: a Guest's page, with no Bubbles yet.
function emptySession(): Extract<Screen, { readonly kind: "in_session" }> {
  return { ...sampleSession(), bubbles: [], notes: [], names: new Map(), justCorrected: new Map() };
}

// The round mark beside a Bubble in each of the eight Speaker colours: named, with its Voice name's first letter, and
// unnamed, with the person; then Voicewell's grey V and a line with no voice yet, as the Invite card and feed show them.
function RoundMarks() {
  const colours = [1, 2, 3, 4, 5, 6, 7, 8];
  return (
    <div className="specimen-marks">
      <div className="specimen-mark-row">
        {colours.map((colour) => (
          <span key={colour} className={`mark speaker-${colour}`}>
            {"ABCDEFGH"[colour - 1]}
          </span>
        ))}
      </div>
      <div className="specimen-mark-row">
        {colours.map((colour) => (
          <span key={colour} className={`mark speaker-${colour}`}>
            <PersonIcon />
          </span>
        ))}
      </div>
      <div className="specimen-mark-row">
        <span className="mark">V</span>
        <span className="mark">
          <PersonIcon />
        </span>
      </div>
    </div>
  );
}

function Specimen() {
  const tokens = sections(tokensText);
  const session = sampleSession();
  return (
    <div className="specimen">
      {(["light", "dark"] as const).map((scheme) => (
        <Half key={scheme} scheme={scheme} tokens={tokens} session={session} />
      ))}
    </div>
  );
}

// Everything once, in `scheme`.
function Half({
  scheme,
  tokens,
  session,
}: {
  readonly scheme: "light" | "dark";
  readonly tokens: readonly Section[];
  readonly session: Extract<Screen, { readonly kind: "in_session" }>;
}) {
  // Each tap of Replay draws the components afresh, so what grows on opening grows again.
  const [replays, setReplays] = useState(0);
  return (
    <main className="specimen-half" data-scheme={scheme}>
      <h1 className="title">{scheme === "light" ? "Light" : "Dark"}</h1>
      {tokens.map((section) => (
        <section key={section.title}>
          <h2 className="section-label">{section.title}</h2>
          <ul className="specimen-tokens">
            {section.tokens.map((token) => (
              <li key={token.name} className="specimen-token">
                <Sample name={token.name} title={section.title} />
                <span>
                  <code>{token.name}</code>
                  <br />
                  <span className="specimen-value">{token.value}</span>
                </span>
              </li>
            ))}
          </ul>
        </section>
      ))}
      <section>
        <h2 className="section-label">Icons</h2>
        <ul className="specimen-tokens">
          {Object.entries(EVERY_ICON).map(([name, Icon]) => (
            <li key={name} className="specimen-token">
              <span className="specimen-icon">
                <Icon />
              </span>
              {name}
            </li>
          ))}
        </ul>
      </section>
      <section key={`parts-${replays}`}>
        <h2 className="section-label">The eight parts</h2>
        <Parts />
      </section>
      <section>
        <h2 className="section-label">The menu: at rest, dragged and open (tap a button to open or close it)</h2>
        <Menus />
      </section>
      <section key={replays}>
        <h2 className="section-label">Components</h2>
        <QuietButton onClick={() => setReplays(replays + 1)}>Replay motion</QuietButton>
        <Components session={session} />
      </section>
    </main>
  );
}

// How the token `name`, of the section titled `title`, looks: a swatch of a colour, text at a text size, a bar as long
// as a spacing step, a box with a corner; else nothing but its value beside it.
function Sample({ name, title }: { readonly name: string; readonly title: string }) {
  const token = `var(${name})`;
  // biome-ignore-start lint/style/noInlineStyles: each sample draws with the one token it shows, named only as the page runs.
  if (/colour/i.test(title)) {
    return <span className="specimen-swatch" style={{ background: token }} />;
  }
  if (/^--text-(?!root|input)/.test(name)) {
    return <span style={{ fontSize: token }}>Aa 가 文 ع</span>;
  }
  if (title.startsWith("Spacing")) {
    return <span className="specimen-bar" style={{ width: token }} />;
  }
  if (title.startsWith("Corners")) {
    return <span className="specimen-corner" style={{ borderRadius: token }} />;
  }
  if (title.startsWith("Shadows") && !/blur|frost/.test(name)) {
    return <span className="specimen-corner" style={{ boxShadow: token }} />;
  }
  // biome-ignore-end lint/style/noInlineStyles: each sample draws with the one token it shows, named only as the page runs.
  return null;
}

// The eight shared parts every place is built from, each in every state it has.
function Parts() {
  const [speaks, setSpeaks] = useState("eng_Latn");
  const [grownFrom, setGrownFrom] = useState<{ readonly row: HTMLElement; readonly asks: "speaks" | "group" } | null>(
    null,
  );
  return (
    <div className="specimen-components">
      <h3 className="section-label">1 · Main button</h3>
      <MainButton>Start session</MainButton>
      <MainButton icon={<GroupIcon />}>Start another session</MainButton>

      <h3 className="section-label">2 · Quiet button</h3>
      <QuietButton>Copy link</QuietButton>
      <div className="button-pair">
        <QuietButton>Share link</QuietButton>
        <QuietButton>Copy link</QuietButton>
      </div>

      <h3 className="section-label">3 · Danger button</h3>
      <DangerButton>End for everyone</DangerButton>

      <h3 className="section-label">4 · Row: a list with icons, a long value wrapping</h3>
      <Rows>
        <Row icon={<LanguageIcon />} label="I speak" value={nameOf(speaks)} end="opens" />
        <Row icon={<GroupIcon />} label="Group" value="Thursday evening Korean conversation club" end="opens" />
        <Row icon={<MicIcon />} label="Mic" end="on" />
        <Row icon={<MicIcon />} label="Mic" end="off" />
        <Row icon={<TrashIcon />} label="Delete Account" look="danger" />
      </Rows>
      <h3 className="section-label">4 · Row: a list without, ending in an action</h3>
      <Rows>
        <Row label="Spring trip" end="chosen" />
        <Row label="Book club" />
        <Row label="New Group" look="action" />
      </Rows>
      <h3 className="section-label">4 · Row: a Receipt, folded open, its total bold</h3>
      <Rows>
        <Row label="Receipt" end="unfolded" onClick={() => undefined} />
        <Row label="Session" value="74 min" />
        <Row label="Tokens in" value="412,300 · $0.10/M" />
        <Row label="Total" value="$3.15" look="total" />
      </Rows>
      <Rows>
        <Row label="Receipt" end="folded" onClick={() => undefined} />
      </Rows>

      <h3 className="section-label">5 · Panel: tap a row</h3>
      <Rows>
        <Row
          icon={<LanguageIcon />}
          label="I speak"
          value={nameOf(speaks)}
          end="opens"
          onClick={(row) => setGrownFrom({ row, asks: "speaks" })}
        />
        <Row
          icon={<GroupIcon />}
          label="Group"
          value="Spring trip"
          end="opens"
          onClick={(row) => setGrownFrom({ row, asks: "group" })}
        />
      </Rows>
      {grownFrom === null ? null : (
        <Panel from={grownFrom.row} closed={() => setGrownFrom(null)}>
          {(close) =>
            grownFrom.asks === "speaks" ? (
              <SpeaksPanel
                speaks={speaks}
                chose={(language) => {
                  setSpeaks(language);
                  close();
                }}
              />
            ) : (
              <GroupChoice close={close} />
            )
          }
        </Panel>
      )}

      <h3 className="section-label">6 · Screen title and calm message</h3>
      <ScreenTitle>New session</ScreenTitle>
      <Calm>The session couldn't start, as no computer was free. Try again in a minute.</Calm>

      <h3 className="section-label">7 · Text field: empty, then filled</h3>
      <TextField placeholder="Group name" />
      <TextField placeholder="Voice name" defaultValue="Chloé" />

      <h3 className="section-label">8 · The start-up bar: finding, setting up, ready</h3>
      <StartupBar words="Finding a computer…" filled={0.08} ready={false} onTap={() => undefined} />
      <StartupBar words="Setting up…" filled={0.6} ready={false} onTap={() => undefined} />
      <StartupBar words="Start session" filled={1} ready onTap={() => undefined} />
      <h3 className="section-label">8 · The start-up bar, running (Replay motion runs it again)</h3>
      <RunningBar />
    </div>
  );
}

// The Group panel: the Account's Groups ending in New Group, which turns the panel into a form, so it springs taller.
function GroupChoice({ close }: { readonly close: () => void }) {
  const [making, setMaking] = useState(false);
  if (making) {
    return (
      <form
        className="panel-stack"
        onSubmit={(event) => {
          event.preventDefault();
          close();
        }}
      >
        <p className="panel-title">New Group</p>
        <TextField placeholder="Group name" />
        <MainButton>Make Group</MainButton>
      </form>
    );
  }
  return (
    <div className="panel-stack">
      <p className="panel-title">Group</p>
      <Rows>
        <Row label="Spring trip" end="chosen" onClick={close} />
        <Row label="Book club" onClick={close} />
        <Row label="New Group" look="action" onClick={() => setMaking(true)} />
      </Rows>
    </div>
  );
}

// The start-up bar as a start runs it: a step every 2 s, as the Front desk's answers come, then ready.
const RUN = [
  { words: "Finding a computer…", filled: 0 },
  { words: "Finding a computer…", filled: 0.08 },
  { words: "Setting up…", filled: 0.6 },
  { words: "Setting up…", filled: 0.95 },
] as const;
function RunningBar() {
  const [step, setStep] = useState(0);
  useEffect(() => {
    if (step > RUN.length - 1) {
      return;
    }
    const later = setTimeout(() => setStep(step + 1), 2000);
    return () => clearTimeout(later);
  }, [step]);
  const now = RUN[step];
  return now === undefined ? (
    <StartupBar words="Start session" filled={1} ready onTap={() => setStep(0)} />
  ) : (
    <StartupBar words={now.words} filled={now.filled} ready={false} onTap={() => undefined} />
  );
}

// The one menu three times, in frames standing for a phone's screen: at rest and ringed, being dragged, and open;
// tapping a button opens or closes its menu.
function Menus() {
  return (
    <div className="specimen-menus">
      <SpecimenMenu place={firstPlace} recording />
      <SpecimenMenu place={(room) => ({ x: room.width * 0.4, y: room.height * 0.3 })} dragging />
      <SpecimenMenu place={(room) => ({ x: 0, y: room.margin })} startsOpen recording />
    </div>
  );
}

function SpecimenMenu({
  place,
  dragging = false,
  startsOpen = false,
  recording = false,
}: {
  readonly place: (room: Room) => Point;
  readonly dragging?: boolean;
  readonly startsOpen?: boolean;
  readonly recording?: boolean;
}) {
  const frame = useRef<HTMLDivElement>(null);
  const [room, setRoom] = useState<Room | null>(null);
  const [open, setOpen] = useState(startsOpen);
  useLayoutEffect(() => {
    if (frame.current !== null) {
      setRoom(roomIn(frame.current));
    }
  }, []);
  const at = room === null ? null : place(room);
  return (
    <div className="specimen-menu-frame" ref={frame}>
      {room === null || at === null ? null : (
        <MenuShape
          at={dragging ? at : docked(at, room)}
          room={room}
          moment={dragging ? "dragged" : open ? "open" : "resting"}
          recording={recording}
          title={GROUP_NAME}
          back={null}
          press={{ onClick: () => setOpen(!open) }}
        >
          <Rows>
            <Row icon={<LanguageIcon />} label="I speak" value="English" end="opens" onClick={() => undefined} />
            <Row icon={<MicIcon />} label="Mic" end={recording ? "on" : "off"} onClick={() => undefined} />
            <Row icon={<InviteIcon />} label="Invite people" end="opens" onClick={() => undefined} />
            <Row icon={<CloseIcon />} label="End session" look="danger" onClick={() => undefined} />
          </Rows>
          <Rows>
            <Row icon={<CreditsIcon />} label="Credits" value="$5.25" end="opens" onClick={() => undefined} />
            <Row icon={<BuyIcon />} label="Buy Credits" end="opens" onClick={() => undefined} />
            <Row icon={<ReceiptIcon />} label="Receipts" end="opens" onClick={() => undefined} />
            <Row icon={<RefundIcon />} label="Refund" end="opens" onClick={() => undefined} />
            <Row icon={<SignOutIcon />} label="Sign out" onClick={() => undefined} />
            <Row icon={<TrashIcon />} label="Delete Account" look="danger" onClick={() => undefined} />
          </Rows>
        </MenuShape>
      )}
    </div>
  );
}

// Every component, drawn with the Phone page's own classes; the feed is the real one, from the sample session.
function Components({ session }: { readonly session: Extract<Screen, { readonly kind: "in_session" }> }) {
  const link = "https://voicewell.test/#invite=specimen";
  const [naming, setNaming] = useState<{ readonly from: HTMLElement; readonly said: string } | null>(null);
  return (
    <div className="specimen-components">
      <h3 className="section-label">You're invited</h3>
      <div className="specimen-place start">
        <ScreenTitle>You're invited</ScreenTitle>
        <Calm>The session is on. Choose the language you read, then join.</Calm>
        <Rows>
          <Row icon={<LanguageIcon />} label="I speak" value="한국어" end="opens" onClick={() => undefined} />
        </Rows>
        <MainButton>Join</MainButton>
      </div>

      <h3 className="section-label">Waiting, as the Host sees it once ready</h3>
      <ol className="feed">
        <InviteCard link={link} copyLabel="Copy link" copy={() => undefined} />
        <li className="waiting">
          <StartupBar words="Start session" filled={1} ready onTap={() => undefined} />
        </li>
      </ol>

      <h3 className="section-label">Waiting, as an early Guest sees it, then once ready</h3>
      <ol className="feed">
        <li className="waiting">
          <StartupBar words="The session is starting…" filled={0.4} ready={false} onTap={() => undefined} />
        </li>
        <li className="waiting">
          <StartupBar words="Join" filled={1} ready onTap={() => undefined} />
        </li>
      </ol>

      <h3 className="section-label">Round marks</h3>
      <RoundMarks />

      <h3 className="section-label">A session (tap a Bubble to name its Voice)</h3>
      <SessionView
        screen={session}
        tapped={(bubble, from) =>
          setNaming({ from, said: session.bubbles.find(({ id }) => id === bubble)?.translated.join(" ") ?? "" })
        }
        first={<InviteCard link={link} copyLabel="Copy link" copy={() => undefined} />}
        glides={false}
      />
      {naming === null ? null : (
        <Panel from={naming.from} closed={() => setNaming(null)}>
          {(close) => <NamingForm said={naming.said} saved={close} />}
        </Panel>
      )}

      <h3 className="section-label">An empty session, as a Guest sees it</h3>
      <SessionView screen={emptySession()} tapped={null} first={null} glides={false} />

      <h3 className="section-label">Start, signed out</h3>
      <div className="specimen-place start">
        <ScreenTitle>Voicewell</ScreenTitle>
        <Calm>Live captions for everyone in the room, each in the language they read.</Calm>
      </div>

      <h3 className="section-label">Start, after a session couldn't start</h3>
      <div className="specimen-place start">
        <ScreenTitle>New session</ScreenTitle>
        <Calm>All rooms are busy, try again soon.</Calm>
        <Rows>
          <Row icon={<GroupIcon />} label="Group" value="Book club" end="opens" onClick={() => undefined} />
          <Row icon={<LanguageIcon />} label="I speak" value="English" end="opens" onClick={() => undefined} />
        </Rows>
        <MainButton>Start session</MainButton>
      </div>

      <h3 className="section-label">Ended</h3>
      <div className="specimen-place ended">
        <ScreenTitle>This session has ended.</ScreenTitle>
        <Rows>
          <Row icon={<ReceiptIcon />} label="This session cost" value="$1.84" />
          <Row icon={<CreditsIcon />} label="Credits left" value="$12.40" />
        </Rows>
        <Rows>
          <Row label="Receipt" end="folded" onClick={() => undefined} />
        </Rows>
        <MainButton>Start another session</MainButton>
      </div>

      <h3 className="section-label">Ended, as an early Guest sees it</h3>
      <div className="specimen-place ended">
        <ScreenTitle>This session has ended.</ScreenTitle>
        <Calm>The Host ended it before it started.</Calm>
      </div>

      <h3 className="section-label">Ended, as an early Guest sees it when the start fails</h3>
      <div className="specimen-place ended">
        <ScreenTitle>This session has ended.</ScreenTitle>
        <Calm>The session couldn't start. The Host can try again.</Calm>
      </div>
    </div>
  );
}

createRoot(document.getElementById("page") as HTMLElement).render(<Specimen />);

// The specimen page, hidden at /specimen.html and linked from nowhere: every design token and every component the
// Phone page draws with, once in light and once in dark, for the owner to review on a phone.
/// <reference types="vite/client" />
import { useState } from "react";
import { createRoot } from "react-dom/client";
import { BackIcon, ChosenIcon, CloseIcon, EVERY_ICON, MenuIcon, OpensIcon } from "./icons";
import { CopyLinkButton, InviteBubble, QrCode } from "./inviting";
import { GROUP_NAME, next, opened, type Screen } from "./pure_piece";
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
              <span className="menu-button">
                <Icon />
              </span>
              {name}
            </li>
          ))}
        </ul>
      </section>
      <section key={replays}>
        <h2 className="section-label">Components</h2>
        <button type="button" className="capsule plain" onClick={() => setReplays(replays + 1)}>
          Replay motion
        </button>
        <Components session={session} scheme={scheme} />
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

// Every component, drawn with the Phone page's own classes; the feed is the real one, from the sample session.
function Components({
  session,
  scheme,
}: {
  readonly session: Extract<Screen, { readonly kind: "in_session" }>;
  readonly scheme: "light" | "dark";
}) {
  const link = "https://voicewell.test/#invite=specimen";
  return (
    <div className="specimen-components">
      <h3 className="section-label">Buttons</h3>
      <div className="menu-stack">
        <button type="button" className="capsule">
          Start session
        </button>
        <button type="button" className="capsule plain">
          Cancel
        </button>
        <button type="button" className="capsule wide danger">
          End for everyone
        </button>
        <CopyLinkButton label="Copy link" copy={() => undefined} />
      </div>

      <h3 className="section-label">I speak</h3>
      <div className="choices">
        <button type="button" className="choice" aria-pressed="true">
          English
        </button>
        <button type="button" className="choice" aria-pressed="false">
          한국어
        </button>
      </div>

      <h3 className="section-label">Starting</h3>
      <p className="bar-label">Setting up the session…</p>
      <div className="bar">
        <div className="bar-filled specimen-filled" />
      </div>

      <h3 className="section-label">A session</h3>
      <InviteBubble link={link} />
      <SessionView screen={session} tapped={null} />

      <h3 className="section-label">The menu</h3>
      <div className="menu open recording">
        <div className="menu-head">
          <strong className="menu-title">Voicewell</strong>
          <span className="menu-button">
            <CloseIcon />
          </span>
        </div>
        <div className="menu-body">
          <p className="menu-about">Translating · English ⇄ 한국어 · 3 here</p>
          <button type="button" className="row">
            <span className="row-label">Invite people</span>
            <span className="row-opens">
              <OpensIcon />
            </span>
          </button>
          <button type="button" className="row">
            <span className="row-label">I speak</span>
            <span className="secondary">English</span>
            <span className="row-opens">
              <OpensIcon />
            </span>
          </button>
          <button type="button" className="row ends">
            End session
          </button>
        </div>
      </div>
      <div className="menu open">
        <div className="menu-head with-back">
          <span className="menu-button">
            <BackIcon />
          </span>
          <strong className="menu-title">I speak</strong>
          <span className="menu-button">
            <CloseIcon />
          </span>
        </div>
        <div className="menu-body">
          <button type="button" className="row" aria-pressed="true">
            <span className="row-label">English</span>
            <span className="row-check">
              <ChosenIcon />
            </span>
          </button>
          <button type="button" className="row" aria-pressed="false">
            <span className="row-label">한국어</span>
          </button>
        </div>
      </div>
      <div className="menu open">
        <div className="menu-head with-back">
          <span className="menu-button">
            <BackIcon />
          </span>
          <strong className="menu-title">Invite people</strong>
        </div>
        <div className="menu-body">
          <div className="menu-invite">
            <QrCode link={link} in="menu" />
            <p className="menu-invite-hint">Point a phone’s camera here</p>
          </div>
          <div className="menu-stack">
            <p className="menu-warning">Captions stop on every phone.</p>
          </div>
        </div>
      </div>
      <div className="menu recording">
        <span className="menu-button">
          <MenuIcon />
        </span>
      </div>

      <h3 className="section-label">Naming a voice</h3>
      <form className="naming-card" onSubmit={(event) => event.preventDefault()}>
        <div className="naming-who">Voice 3 said</div>
        <div className="naming-said">“Je peux partager”</div>
        <label className="naming-ask" htmlFor={`voice-name-${scheme}`}>
          Who is this?
        </label>
        <input id={`voice-name-${scheme}`} placeholder="Their name" className="text-box" />
        <button type="submit" className="save">
          Save
        </button>
      </form>

      <h3 className="section-label">Signed in</h3>
      <p className="group-name">{GROUP_NAME}</p>
      <p className="signed-in-as">Signed in as ana@example.com</p>
      <p className="account-line">Credits: 120</p>
      <ul className="history">
        <li>Bought 100 Credits</li>
      </ul>
      <p className="receipt">{"Receipt\n12 minutes · 24 Credits"}</p>
      <div className="name-form">
        <input placeholder="New Group's name" className="text-box grows" />
        <button type="button" className="capsule">
          Make
        </button>
      </div>

      <h3 className="section-label">Ended</h3>
      <div className="specimen-ended">
        <p className="ended-title">The session has ended.</p>
        <p className="secondary">{GROUP_NAME}</p>
      </div>
    </div>
  );
}

createRoot(document.getElementById("page") as HTMLElement).render(<Specimen />);

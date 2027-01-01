import type { Connection, Happened } from "../page/src/core/happening";
import type { Effect } from "../page/src/core/step";
import type { LanguageCode, ToPhone } from "../page/src/wire/session_messages";
import { helps, may, type Possible, seldom } from "./possible";
import type { BubbleRead, PlayedSession } from "./session";
import type { SessionsHosted } from "./sessions_hosted";

type Connecting = Extract<Effect, { readonly kind: "connect" }>;

type TellingSession = Extract<Effect, { readonly kind: "tell_session" }>;

type SendingAudio = Extract<Effect, { readonly kind: "send_audio" }>;

export class ConnectionsHeld {
  readonly #sessions: SessionsHosted;
  readonly #happened: Happened;
  readonly #now: () => number;
  #text: { readonly to: Connecting; readonly session: PlayedSession | null } | null = null;
  #mic: "starting" | "open" | null = null;
  #arriving: readonly ToPhone[] = [];

  constructor(
    sessions: SessionsHosted,
    { happened, now }: { readonly happened: Happened; readonly now: () => number },
  ) {
    this.#sessions = sessions;
    this.#happened = happened;
    this.#now = now;
  }

  get micIsOpen(): boolean {
    return this.#mic !== null;
  }

  get sessionReadsIn(): LanguageCode | null {
    return this.#text?.session?.languageOfPhone ?? null;
  }

  get toldBySession(): readonly BubbleRead[] | null {
    return this.#arriving.length === 0 ? (this.#text?.session?.toldPhone ?? null) : null;
  }

  get namesHeard(): number {
    return this.#text?.session?.namesHeard ?? 0;
  }

  connect(to: Connecting): void {
    this.#text = { to, session: null };
  }

  record(): void {
    this.#mic = "starting";
  }

  send(sent: TellingSession | SendingAudio): void {
    const session = this.#text?.session;
    if (!session || (sent.connection === "audio" && this.#mic !== "open")) {
      throw new Error(`The page sent on its ${sent.connection} connection, which it doesn't hold open`);
    }
    if (sent.connection === "text") {
      session.hears(sent.message);
    }
  }

  letGo(connection: Connection): void {
    if (connection === "audio") {
      this.#mic = null;
      return;
    }
    this.#text?.session?.left();
    this.#text = null;
    this.#arriving = [];
  }

  deliver(): void {
    for (let [next] = this.#arriving; next !== undefined; [next] = this.#arriving) {
      this.#arriving = this.#arriving.slice(1);
      this.#happened({ kind: "message_arrived", text: JSON.stringify(next) });
    }
  }

  mayHappen(): readonly Possible[] {
    return [...this.#textMay(), ...this.#micMay()];
  }

  #textMay(): readonly Possible[] {
    if (this.#text === null) {
      return [];
    }
    const { to, session } = this.#text;
    const reached = session === null ? this.#sessions.reached({ address: to.address, key: to.first.key }) : null;
    if (reached === null) {
      const closes = this.#closes("text");
      return [session === null ? helps(closes) : closes];
    }
    const letsIn = may({ sort: "they are let in", says: "the session lets them in" }, () => {
      this.#text = { to, session: reached.talk };
      reached.talk.letIn({
        hosts: reached.hosts,
        tell: (message) => {
          this.#arriving = [...this.#arriving, message];
        },
      });
    });
    return [helps(letsIn), this.#closes("text")];
  }

  #micMay(): readonly Possible[] {
    const mic = (says: string, happens: () => void) => may({ sort: "the mic", says }, happens);
    switch (this.#mic) {
      case null:
        return [];
      case "starting":
        return [
          helps(
            mic("the mic starts", () => {
              this.#mic = "open";
              this.#happened({ kind: "recorder_started", rate: 48_000, at: this.#now() });
            }),
          ),
          mic("the phone refuses its mic", () => {
            this.#mic = null;
            this.#happened({ kind: "recorder_failed" });
          }),
        ];
      case "open":
        return [
          mic("the mic hears something", () => this.#happened({ kind: "mic_heard", samples: new Float32Array([0.5]) })),
          mic("a call stops the mic", () => this.#happened({ kind: "recorder_stopped" })),
          this.#closes("audio"),
        ];
    }
  }

  #closes(connection: Connection): Possible {
    return seldom(
      may({ sort: "a connection is lost", says: `the ${connection} connection is lost` }, () =>
        this.#happened({ kind: "connection_closed", connection }),
      ),
    );
  }
}

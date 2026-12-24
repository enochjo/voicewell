// The shipped page in a real browser, for what only the Real World's own code sees of a phone: its mic, its storage and the
// page's own address.

import { execFile } from "node:child_process";
import { existsSync } from "node:fs";
import { env } from "node:process";
import { promisify } from "node:util";
import { devices, type Page, webkit } from "playwright";
import type { Answered, AnswerTo, AskName } from "../../page/src/core/front_desk";

// The shipped page, built here, apart from the one the Front desk serves.
const PAGE_FILES = "node_modules/.cache/real_page";
const ORIGIN = "https://voicewell.test";

const { webkitReserved }: { webkitReserved(): Promise<{ givenBack(): Promise<void> }> } = await import(
  "../../../scripts/running_tests/memory_budget.mjs" as string
);

/** @public Whether there is a browser to open it in. scripts/test holds that there is; GitHub's Tests install none. */
export const BROWSER_HERE = existsSync(webkit.executablePath());

type Asked = Answered["asked"];

/** @public What the page meets as it opens. */
export interface PhoneGiven {
  /** What it is opened at: a path on its own origin. */
  readonly address: string;
  /** What the browser keeps for it, null for nothing. */
  readonly kept: string | null;
  /** Whether the browser's storage works, is refused to the page, or is too full to keep more. */
  readonly storage: "works" | "refused" | "full";
  /** What the Front desk answers. One that isn't here gets no answer the page can read. */
  readonly answers: (asked: Asked) => AnswerTo<AskName> | null;
  /** Whether the audio connection opens, or is left opening for good. */
  readonly audioOpens: boolean;
}

/** @public The shipped page, open on a phone, with a session that lets it in. */
export interface ShippedPage {
  readonly page: Page;
  /** Each audio connection it asked for, in order: whether it goes on, and how many bytes of sound the session has had. */
  recordings(): readonly { readonly open: boolean; readonly heard: number }[];
  /** Whether the phone's mic is on for the page. */
  micOn(): Promise<boolean>;
  /** The phone does this to the mic: mutes it; stops the page's audio, as for a call; or takes the mic away. */
  phoneDoes(what: "mutes" | "pauses audio" | "ends track"): Promise<void>;
  /** The session tells the page that it has ended. */
  sessionEnds(): void;
  closed(): Promise<void>;
}

declare global {
  interface Window {
    /** The mic as the page's own script finds it, kept for phoneDoes: a headless browser has none. */
    readonly mic: { audio: AudioContext | null; track: MediaStreamTrack | null };
  }
}

// The page built, once for a run.
let building: Promise<unknown> | undefined;
const built = () => {
  building ??= promisify(execFile)(
    "node_modules/.bin/vite",
    ["build", "--logLevel", "error", "--emptyOutDir", "--outDir", `../../${PAGE_FILES}`],
    { env: { ...env, NODE_ENV: "production" } },
  );
  return building;
};

/** @public Opens the shipped page. Its clock can be moved on. */
export async function shippedPage(given: PhoneGiven): Promise<ShippedPage> {
  await built();
  const reserved = await webkitReserved();
  const browser = await webkit.launch();
  const localStorage = given.kept === null ? [] : [{ name: "kept", value: given.kept }];
  const context = await browser.newContext({
    ...devices["iPhone 15"],
    storageState: { cookies: [], origins: [{ origin: ORIGIN, localStorage }] },
  });
  const page = await context.newPage();
  await page.clock.install();
  await context.route("**/*", async (route) => {
    const { origin, pathname } = new URL(route.request().url());
    if (origin !== ORIGIN) {
      await route.abort();
    } else if (route.request().method() === "POST") {
      await route.fulfill({ json: given.answers(route.request().postDataJSON()) });
    } else {
      await route.fulfill({ path: `${PAGE_FILES}${pathname === "/" ? "/index.html" : pathname}` });
    }
  });
  let sessionEnds = () => {};
  await page.routeWebSocket("wss://session.voicewell.test/phone", (connection) => {
    sessionEnds = () => connection.send(JSON.stringify({ kind: "session_ended" }));
    connection.onMessage((said) => {
      if (JSON.parse(String(said)).kind === "arrived") {
        connection.send(JSON.stringify({ kind: "let_in", audio_key: "audio-key" }));
      }
    });
  });
  const recordings: { open: boolean; heard: number }[] = [];
  await page.routeWebSocket("wss://session.voicewell.test/phone/audio", async (connection) => {
    const recording = { open: given.audioOpens, heard: 0 };
    recordings.push(recording);
    connection.onMessage((said) => {
      recording.heard += typeof said === "string" ? 0 : said.length;
    });
    connection.onClose(() => {
      recording.open = false;
    });
    // It opens as this returns.
    await (given.audioOpens ? undefined : new Promise(() => {}));
  });
  await page.addInitScript(storageMade, given.storage);
  await page.addInitScript(micGiven);
  await page.goto(ORIGIN + given.address);
  return {
    page,
    recordings: () => recordings.map((each) => ({ ...each })),
    micOn: () => page.evaluate(() => window.mic.track?.readyState === "live"),
    phoneDoes: (what) =>
      page.evaluate(async (what) => {
        const { audio, track } = window.mic;
        switch (what) {
          case "mutes":
            (track as MediaStreamTrack).enabled = false;
            track?.dispatchEvent(new Event("mute"));
            return;
          case "pauses audio":
            await audio?.suspend();
            return;
          case "ends track":
            // A track a page stops itself tells it nothing.
            track?.stop();
            track?.dispatchEvent(new Event("ended"));
            return;
        }
      }, what),
    sessionEnds: () => sessionEnds(),
    closed: async () => {
      await browser.close();
      await reserved.givenBack();
    },
  };
}

// Run in the page before its own script: its storage as `storage` says.
function storageMade(storage: PhoneGiven["storage"]): void {
  const failing = (name: string) => () => {
    throw new DOMException("", name);
  };
  switch (storage) {
    case "works":
      return;
    // As Safari does with all cookies blocked.
    case "refused":
      Object.defineProperty(window, "localStorage", { get: failing("SecurityError") });
      return;
    case "full":
      Storage.prototype.setItem = failing("QuotaExceededError");
      return;
  }
}

// Run in the page before its own script: a mic that hears a tone.
function micGiven(): void {
  const Audio = window.AudioContext;
  const mic: Window["mic"] = { audio: null, track: null };
  Object.assign(window, {
    mic,
    AudioContext: class extends Audio {
      constructor(options?: AudioContextOptions) {
        super(options);
        mic.audio = this;
      }
    },
  });
  const getUserMedia = async () => {
    const sounding = new Audio();
    const tone = sounding.createOscillator();
    const heard = sounding.createMediaStreamDestination();
    tone.connect(heard);
    tone.start();
    await sounding.resume();
    mic.track = heard.stream.getAudioTracks()[0] ?? null;
    return heard.stream;
  };
  Object.defineProperty(navigator, "mediaDevices", { value: { getUserMedia } });
}

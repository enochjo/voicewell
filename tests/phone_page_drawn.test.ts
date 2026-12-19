// The Phone page as an iPhone draws it, its Front desk and session faked: every place, and every pop-up open on one,
// in every stress state of DESIGN_STANDARDS.md. Each is pictured into phone_page/shots for a person or agent to look
// at, and the test fails where any words are cut off.
import { type BrowserContext, devices, type Page, webkit } from "playwright";
import { build } from "vite";
import { afterAll, beforeAll, describe, expect, test } from "vitest";
import type {
  Groups,
  GuestsPhone,
  HostsPhone,
  ReceiptKept,
  SignedIn,
  SignedOut,
  Starting,
  StartProgress,
  ToPhone,
} from "../phone_page/src/phone_link";

const PAGE = "https://voicewell.test";
const SESSION = "https://session.voicewell.test";
// Where the pictures go, and where the page is built to and served from; this file runs from the repository's root.
const SHOTS = "phone_page/shots";
const PAGE_FILES = "phone_page/dist";

// The figures a view shows: the ones a session usually has, or the longest a real one does.
interface Values {
  readonly computer: string;
  readonly tokensIn: string;
  readonly tokensOut: string;
  readonly group: string;
  readonly voice: string;
  readonly said: readonly string[];
}
const TYPICAL: Values = {
  computer: "RTX A4000 · $0.25/h",
  tokensIn: "3,627 · $0.10/M",
  tokensOut: "244 · $0.50/M",
  group: "Family",
  voice: "Mum",
  said: ["Did you remember to bring the charger?", "Yes, it's in the blue bag by the door."],
};
const LONGEST: Values = {
  computer: "NVIDIA RTX 2000 Ada Generation · $0.24/h",
  tokensIn: "36,273 · $0.10/M",
  tokensOut: "24,440 · $0.50/M",
  group: "Thursday evening Korean conversation club",
  voice: "Maximilian Alexander-Featherstonehaugh",
  said: [
    "i just love how responsive things are but i don't know whether it will hold up once everybody in the room starts talking over each other",
    "Antidisestablishmentarianism-adjacent-supercalifragilistic",
  ],
};

// One way a view is drawn: on which phone, light or dark, at which text size, scrolled or with the keyboard up, and
// with which figures.
interface State {
  readonly name: string;
  readonly phone: keyof typeof devices;
  readonly dark: boolean;
  // The body size the phone's text-size setting gives, in CSS pixels; iPhone's default is 17.
  readonly textSize: number;
  readonly values: Values;
  readonly scrolled: "top" | "middle" | "bottom";
  readonly keyboard: boolean;
}
const AT_REST: State = {
  name: "at rest",
  phone: "iPhone 15 Pro",
  dark: false,
  textSize: 17,
  values: TYPICAL,
  scrolled: "top",
  keyboard: false,
};
// The largest the text-size setting offers without Larger Accessibility Sizes, iOS's xxxLarge.
const LARGEST_TEXT = 23;
// How much of an iPhone 15 Pro's screen the keyboard and its AutoFill bar take, in CSS pixels, measured on a
// screenshot of the naming card on the owner's phone.
const KEYBOARD_HEIGHT = 386;

// A view: a place, or a pop-up open on one, reached by `reach` on a page opened on `opened`, with the Front desk and
// session faked as `fakes` says.
interface View {
  readonly name: string;
  readonly fakes: Fakes;
  readonly opened?: string;
  readonly reach: (page: Page, values: Values) => Promise<void>;
  // Whether it has a text field the keyboard comes up for, focused once reached.
  readonly typed?: boolean;
}

// Who the fake Front desk takes the reader for: signed out, a signed-in Host whose session gets as far as `session`
// (still getting a GPU, live, or ended), or a Guest in a live session.
type Fakes =
  | { readonly kind: "signed_out" }
  | { readonly kind: "host"; readonly session: "waiting" | "live" | "ended" }
  | { readonly kind: "guest" };

const HOST: Fakes = { kind: "host", session: "live" };
const HOST_ENDED: Fakes = { kind: "host", session: "ended" };
const tap = (page: Page, name: string) => page.getByRole("button", { name, exact: true }).first().click();
// Taps Start session, then, once the session is ready, the start-up bar, which starts the mic.
const startSession = async (page: Page) => {
  await tap(page, "Start session");
  await settled(page);
  await tap(page, "Start session");
};
const openMenu = (page: Page) => page.getByRole("button", { name: "Menu" }).click();

const VIEWS: readonly View[] = [
  { name: "start signed out", fakes: { kind: "signed_out" }, reach: async () => {} },
  { name: "start", fakes: HOST, reach: async () => {} },
  {
    name: "start group panel",
    fakes: HOST,
    reach: async (page, values) => {
      await tap(page, `Group ${values.group}`);
    },
  },
  {
    name: "start new group",
    fakes: HOST,
    typed: true,
    reach: async (page, values) => {
      await tap(page, `Group ${values.group}`);
      await tap(page, "New Group");
    },
  },
  { name: "waiting", fakes: { kind: "host", session: "waiting" }, reach: (page) => tap(page, "Start session") },
  { name: "session", fakes: HOST, reach: startSession },
  {
    name: "naming card",
    fakes: HOST,
    typed: true,
    reach: async (page, values) => {
      await startSession(page);
      await page.getByText(values.voice).first().click();
    },
  },
  { name: "ended", fakes: HOST_ENDED, reach: startSession },
  {
    name: "ended receipt",
    fakes: HOST_ENDED,
    reach: async (page) => {
      await startSession(page);
      await tap(page, "Receipt");
    },
  },
  {
    name: "you're invited",
    fakes: { kind: "guest" },
    opened: `/#${new URLSearchParams({ session_address: SESSION, invite: "the-invite" })}`,
    reach: async () => {},
  },
  { name: "menu", fakes: HOST, reach: openMenu },
  {
    name: "menu receipts",
    fakes: HOST,
    reach: async (page) => {
      await openMenu(page);
      await tap(page, "Receipts");
    },
  },
];

let browser: Awaited<ReturnType<typeof webkit.launch>>;

beforeAll(async () => {
  // As scripts/build-phone-page builds it.
  await build({ configFile: "vite.config.ts", logLevel: "error" });
  browser = await webkit.launch();
}, 120_000);

afterAll(async () => {
  await browser?.close();
});

// Views drawn at once; guessed.
const AT_ONCE = 6;

describe("Words are never cut off", () => {
  test("no place or pop-up cuts off any words, in any stress state", { timeout: 10 * 60_000 }, async () => {
    const cut: string[] = [];
    const waiting = [...VIEWS];
    const drawer = async () => {
      for (let view = waiting.shift(); view !== undefined; view = waiting.shift()) {
        for (const state of statesOf(view)) {
          const words = await cutOffWhenDrawn(view, state);
          cut.push(...words.map((each) => `${view.name} -- ${state.name}: "${each}`));
        }
      }
    };
    await Promise.all(Array.from({ length: AT_ONCE }, drawer));
    expect(cut.sort().join("\n")).toBe("");
  });
});

// The stress states a view is drawn in: at rest, then each changed one way from it.
function statesOf(view: View): readonly State[] {
  return [
    AT_REST,
    { ...AT_REST, name: "scrolled to the middle", scrolled: "middle" },
    { ...AT_REST, name: "scrolled to the bottom", scrolled: "bottom" },
    ...(view.typed ? [{ ...AT_REST, name: "keyboard up", keyboard: true }] : []),
    { ...AT_REST, name: "dark", dark: true },
    { ...AT_REST, name: "largest text", textSize: LARGEST_TEXT },
    { ...AT_REST, name: "smallest phone", phone: "iPhone SE" },
    { ...AT_REST, name: "largest phone", phone: "iPhone 15 Pro Max" },
    { ...AT_REST, name: "longest values", values: LONGEST },
  ];
}

// Draws `view` in `state`, pictures it for a person to look at, and gives each run of its words cut off and what cut
// it off.
async function cutOffWhenDrawn(view: View, state: State): Promise<readonly string[]> {
  const context = await browser.newContext({
    ...devices[state.phone],
    colorScheme: state.dark ? "dark" : "light",
    reducedMotion: "reduce",
  });
  try {
    const page = await context.newPage();
    await servedWithFakes(context, view.fakes, state.values);
    await page.addInitScript(phoneSettings, { textSize: state.textSize });
    await page.goto(PAGE + (view.opened ?? "/"));
    await settled(page);
    await view.reach(page, state.values);
    await settled(page);
    if (state.keyboard) {
      const screen = page.viewportSize();
      if (screen === null) {
        throw new Error("Every phone a view is drawn on has a screen size");
      }
      await page.setViewportSize({ width: screen.width, height: screen.height - KEYBOARD_HEIGHT });
      await page.getByRole("textbox").first().focus();
      await settled(page);
    }
    if (state.scrolled !== "top") {
      if (!(await page.evaluate(scrolledTo, state.scrolled))) {
        return [];
      }
      await settled(page);
    }
    await page.screenshot({ path: `${SHOTS}/${view.name} -- ${state.name}.png` });
    return await page.evaluate(cutOff);
  } finally {
    await context.close();
  }
}

// Serves the built page, and plays the Front desk and the session at their addresses, saying what `fakes` says with
// `values`' figures.
async function servedWithFakes(context: BrowserContext, fakes: Fakes, values: Values): Promise<void> {
  const receipt: ReceiptKept["receipt"] = {
    date: "Sat 19 Dec",
    computer: values.computer,
    start_up: "2 min",
    session: "3 min",
    computer_cost: "$0.02",
    tokens_in: values.tokensIn,
    tokens_out: values.tokensOut,
    translation_cost: "$0.00",
    total: "$0.02",
    credits_before: "$9.95",
    credits_after: "$9.93",
    out_of_credits: false,
  };
  const signedIn: SignedIn = {
    kind: "signed_in",
    mark: "the-sign-in",
    name: "Alex",
    credits: "$9.93",
    history: ["$5.00 gift to try Voicewell", "−$0.02 session on Sat 19 Dec"],
    receipts: [receipt],
    buy_offers: ["$5", "$10", "$20"],
  };
  const signedOut: SignedOut = { kind: "signed_out", google_client_id: "the-client" };
  const groups: Groups = { kind: "groups", ids: ["the-group"], names: [values.group] };
  const starting: Starting = {
    kind: "starting",
    mark: "the-mark",
    hosting: fakes.kind !== "guest",
    session_address: SESSION,
    invite: "the-invite",
  };
  const progress: StartProgress =
    fakes.kind === "host" && fakes.session === "waiting"
      ? { kind: "getting_a_gpu", expected_seconds: 120, elapsed_seconds: 40 }
      : fakes.kind === "guest"
        ? { kind: "guest_way_in", session_address: SESSION, invite: "the-invite" }
        : { kind: "way_in", session_address: SESSION, host_pass: "the-host-pass" };
  const answers: Readonly<Record<string, object>> = {
    "/account": fakes.kind === "host" ? signedIn : signedOut,
    "/groups": groups,
    "/sessions": starting,
    "/sessions/progress": progress,
    "/sessions/receipt": { kind: "receipt_kept", receipt } satisfies ReceiptKept,
  };
  // Google's sign-in script is outside what is drawn here; without it, its button's space stays empty.
  await context.route("https://accounts.google.com/**", (route) => route.abort());
  await context.route(`${PAGE}/**`, (route) => {
    const path = new URL(route.request().url()).pathname;
    if (route.request().method() === "POST") {
      const answer = answers[path];
      return answer === undefined ? route.fulfill({ status: 404 }) : route.fulfill({ json: answer });
    }
    return route.fulfill({ path: `${PAGE_FILES}${path === "/" ? "/index.html" : path}` });
  });
  // The session tells a Phone it is in at once, and what was said once its mic is on.
  let phone: ((message: ToPhone) => void) | null = null;
  await context.routeWebSocket(/^wss:\/\/session\.voicewell\.test\//, (socket) => {
    const said = (message: ToPhone) => socket.send(JSON.stringify(message));
    if (new URL(socket.url()).pathname === "/phone") {
      phone = said;
      said(
        fakes.kind === "guest"
          ? ({ kind: "guests_phone", audio_path: "/audio" } satisfies GuestsPhone)
          : ({ kind: "hosts_phone", invite: "the-invite", audio_path: "/audio" } satisfies HostsPhone),
      );
    } else if (phone !== null) {
      saySession(phone, fakes, values);
    }
  });
}

// What a session tells a Phone once its mic is on: two Voices' Bubbles, and its end if `fakes` says it ended.
function saySession(said: (message: ToPhone) => void, fakes: Fakes, values: Values): void {
  said({ kind: "voice_named", voice: 1, name: values.voice });
  said({ kind: "voice_named", voice: 2, name: "Sam" });
  values.said.forEach((words, at) => {
    said({
      kind: "bubble",
      id: at + 1,
      voice: (at % 2) + 1,
      translated: words.split(" "),
      spoken: [],
      heard: words.split(" "),
      speaking: false,
      not_translated: false,
    });
  });
  if (fakes.kind === "host" && fakes.session === "ended") {
    said({ kind: "session_ended" });
  }
}

// Run in the page before its own script: the phone's text-size setting, and a mic that hears silence, as a phone
// whose owner allowed it.
function phoneSettings({ textSize }: { readonly textSize: number }): void {
  document.addEventListener("DOMContentLoaded", () => {
    const style = document.createElement("style");
    style.textContent = `html { font-size: ${textSize}px !important; }`;
    document.head.append(style);
  });
  Object.defineProperty(navigator, "mediaDevices", {
    value: {
      getUserMedia: async () => new AudioContext().createMediaStreamDestination().stream,
    },
  });
}

// Waits until the page has stopped moving and is drawn as it stands.
async function settled(page: Page): Promise<void> {
  await page.waitForLoadState("networkidle");
  await page.waitForFunction(() => document.getAnimations().every((motion) => motion.playState !== "running"));
  await page.evaluate(
    () => new Promise((drawn) => requestAnimationFrame(() => requestAnimationFrame(() => drawn(null)))),
  );
}

// Run in the page: scrolls what scrolls, an open pop-up's words before the page under it, to `to`; false when
// nothing scrolls.
function scrolledTo(to: "middle" | "bottom"): boolean {
  const scrolling = [...document.querySelectorAll<HTMLElement>("body *"), document.documentElement].find((element) => {
    const look = getComputedStyle(element);
    const scrolls = element === document.documentElement || look.overflowY === "auto" || look.overflowY === "scroll";
    return scrolls && element.scrollHeight > element.clientHeight + 1;
  });
  if (scrolling === undefined) {
    return false;
  }
  const room = scrolling.scrollHeight - scrolling.clientHeight;
  scrolling.scrollTop = to === "bottom" ? room : room / 2;
  return true;
}

// Run in the page: each run of words shown cut off, by an ellipsis, by the edge of what holds it or by the screen's
// edge, with what cut it off.
function cutOff(): string[] {
  const cut = new Set<string>();
  // Whether `inside` scrolls up and down within `clipping`, so what lies past its top or bottom is scrolled to.
  const scrollsWithin = (inside: Element, clipping: Element) => {
    for (let at = inside.parentElement; at !== null && at !== clipping; at = at.parentElement) {
      const down = getComputedStyle(at).overflowY;
      if (down === "auto" || down === "scroll") {
        return true;
      }
    }
    return false;
  };
  const shownBy = (element: Element) => {
    // Words a reader can't reach, such as a closed menu's, are put away, not cut off.
    if (element.closest("[inert]") !== null || !element.checkVisibility({ opacityProperty: true })) {
      return "";
    }
    return element instanceof HTMLInputElement
      ? element.placeholder
      : [...element.childNodes]
          .filter((node) => node.nodeType === Node.TEXT_NODE)
          .map((node) => node.textContent ?? "")
          .join("")
          .trim();
  };
  const reachOf = (element: Element) => {
    if (element instanceof HTMLInputElement) {
      return element.getBoundingClientRect();
    }
    const range = document.createRange();
    range.selectNodeContents(element);
    return range.getBoundingClientRect();
  };
  const everything = [...document.querySelectorAll<HTMLElement>("body *")];
  for (const element of everything) {
    const words = shownBy(element);
    const reach = words ? reachOf(element) : null;
    // Nothing on the Phone page scrolls sideways, so words past the screen's sides are never seen.
    if (reach !== null && reach.width > 0 && (reach.left < -1 || reach.right > window.innerWidth + 1)) {
      cut.add(`${words.slice(0, 60)}", cut off by the screen's edge`);
    }
  }
  for (const clipping of everything) {
    const look = getComputedStyle(clipping);
    const clipsAcross = look.overflowX !== "visible";
    const clipsDown = look.overflowY === "hidden" || look.overflowY === "clip";
    if (look.textOverflow === "ellipsis" && clipping.scrollWidth > clipping.clientWidth + 1) {
      cut.add(`${(clipping.textContent ?? "").trim().slice(0, 60)}", ended in an ellipsis`);
    }
    if (!clipsAcross && !clipsDown) {
      continue;
    }
    const edge = clipping.getBoundingClientRect();
    for (const inside of [clipping, ...clipping.querySelectorAll("*")]) {
      const words = shownBy(inside);
      if (!words) {
        continue;
      }
      const reach = reachOf(inside);
      const across = reach.left < edge.left - 1 || reach.right > edge.right + 1;
      const down = (reach.top < edge.top - 1 || reach.bottom > edge.bottom + 1) && !scrollsWithin(inside, clipping);
      if ((clipsAcross && across && reach.width > 0) || (clipsDown && down && reach.height > 0)) {
        cut.add(`${words.slice(0, 60)}", cut off by .${clipping.className || clipping.tagName.toLowerCase()}`);
      }
    }
  }
  return [...cut];
}

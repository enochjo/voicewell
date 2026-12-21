// The Phone page as an iPhone draws it, its Front desk and session faked: every place, and every pop-up open on one,
// in every stress state below. Each is pictured into phone_page/shots for a person or agent to look
// at, and the test fails where any words are cut off or a Bubble's divider isn't drawn.

import type jsQR from "jsqr";
import { type BrowserContext, devices, type Page, type WebSocketRoute, webkit } from "playwright";
import { build } from "vite";
import { afterAll, beforeAll, describe, expect, test } from "vitest";
import type {
  AllRoomsBusy,
  Bubble,
  Groups,
  GuestsPhone,
  HostsPhone,
  ReceiptKept,
  ReceiptNotYet,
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
// The QR code reader a picture of the code is read with, in the page, as a script that names itself jsQR.
const QR_READER = "node_modules/jsqr/dist/jsQR.js";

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

// One way a view is drawn: on which phone, light or dark, at which text size, scrolled or with the keyboard up, with
// which figures, and whether the phone asks to Reduce Motion.
interface State {
  readonly name: string;
  readonly phone: keyof typeof devices;
  readonly dark: boolean;
  // The body size the phone's text-size setting gives, in CSS pixels; iPhone's default is 17.
  readonly textSize: number;
  readonly values: Values;
  readonly scrolled: "top" | "middle" | "bottom";
  readonly keyboard: boolean;
  readonly reduceMotion: boolean;
}
const AT_REST: State = {
  name: "at rest",
  phone: "iPhone 15 Pro",
  dark: false,
  textSize: 17,
  values: TYPICAL,
  scrolled: "top",
  keyboard: false,
  reduceMotion: false,
};
// The largest the text-size setting offers without Larger Accessibility Sizes, iOS's xxxLarge.
const LARGEST_TEXT = 23;
// How many moves a drag of the menu's button is made of, so it moves far enough to count as a drag.
const DRAG_STEPS = 10;
// How much of an iPhone 15 Pro's screen the keyboard and its AutoFill bar take, in CSS pixels, measured on a
// screenshot of the naming card on the owner's phone.
const KEYBOARD_HEIGHT = 386;
// The least a control can be to tap, in CSS pixels: Apple's 44pt.
const TAP_MIN = 44;

// A view: a place, or a pop-up open on one, reached by `reach` on a page opened on `opened`, with the Front desk and
// session faked as `fakes` says.
interface View {
  readonly name: string;
  readonly fakes: Fakes;
  readonly opened?: string;
  readonly reach: (page: Page, values: Values) => Promise<void>;
  // Whether it has a text field the keyboard comes up for, focused once reached.
  readonly typed?: boolean;
  // Whether it shows Bubbles, the words said first, each with its divider above the words heard beneath.
  readonly bubbles?: boolean;
}

// Who the fake Front desk takes the reader for: signed out, a signed-in Host whose session gets as far as `session`, or
// a Guest whose does. A Host's session may be refused for all rooms busy, still be getting a GPU, be live with two
// Voices' Bubbles, with none, or with every kind of thing a feed shows, stop letting the Phone in after its Bubbles, or
// have ended, with its Receipt kept unless `receipt` is false. A Guest's may still be getting a GPU, be live, be live
// once the Guest has waited for it, or have ended.
type Fakes =
  | { readonly kind: "signed_out" }
  | {
      readonly kind: "host";
      readonly session: "busy" | "waiting" | "live" | "empty" | "every kind" | "lost" | "ended";
      readonly receipt?: false;
    }
  | { readonly kind: "guest"; readonly session: "waiting" | "live" | "waited" | "ended" };

// The close the Session app gives a Phone it doesn't let in, as the Phone link names it.
const NOT_LET_IN = 4003;

const HOST: Fakes = { kind: "host", session: "live" };
const HOST_ENDED: Fakes = { kind: "host", session: "ended" };
const GUEST: Fakes = { kind: "guest", session: "live" };
const INVITE_LINK = `/#${new URLSearchParams({ session_address: SESSION, invite: "the-invite" })}`;
const tap = (page: Page, name: string) => page.getByRole("button", { name, exact: true }).first().click();
// Taps Start session, then, once the session is ready, the waiting card's Start session, which starts the mic.
const startSession = async (page: Page) => {
  await tap(page, "Start session");
  await settled(page);
  await tap(page, "Start session");
};
const openMenu = (page: Page) => page.getByRole("button", { name: "Menu" }).click();
// Opens the menu, then its row whose words start with `label`, whatever value the row shows after them.
const openRow = async (page: Page, label: string) => {
  await openMenu(page);
  await settled(page);
  await page
    .getByRole("button", { name: new RegExp(`^${label}`) })
    .first()
    .click();
};
// Drags the menu's button from where it starts, two-thirds down, to the top of the screen, so the menu grows down.
const dragMenuToTop = async (page: Page) => {
  const button = await page.getByRole("button", { name: "Menu" }).boundingBox();
  if (button === null) {
    throw new Error("The menu's button is drawn on every place");
  }
  const across = button.x + button.width / 2;
  await page.mouse.move(across, button.y + button.height / 2);
  await page.mouse.down();
  await page.mouse.move(across, 0, { steps: DRAG_STEPS });
  await page.mouse.up();
  await settled(page);
};
// The menu's own pages: those a Host's session offers, those the Account offers on Start, and a Guest's.
const MENU_PAGES: readonly View[] = [
  ...["My language", "Invite people", "End session"].map((label) => ({
    name: `menu ${label.toLowerCase()}`,
    fakes: HOST,
    reach: async (page: Page) => {
      await startSession(page);
      await openRow(page, label);
    },
  })),
  ...["Credits", "Buy Credits", "Refund", "Delete Account"].map((label) => ({
    name: `menu ${label.toLowerCase()}`,
    fakes: HOST,
    reach: (page: Page) => openRow(page, label),
  })),
  {
    name: "menu become a member",
    fakes: GUEST,
    opened: INVITE_LINK,
    reach: async (page) => {
      await tap(page, "Join");
      await openRow(page, "Become a Member");
    },
  },
];
const VIEWS: readonly View[] = [
  { name: "start signed out", fakes: { kind: "signed_out" }, reach: async () => {} },
  { name: "start", fakes: HOST, reach: async () => {} },
  { name: "start problem", fakes: { kind: "host", session: "busy" }, reach: (page) => tap(page, "Start session") },
  {
    name: "start group panel",
    fakes: HOST,
    reach: async (page, values) => {
      await tap(page, `Group ${values.group}`);
    },
  },
  {
    name: "start my language",
    fakes: HOST,
    reach: (page) => page.getByRole("button", { name: /^My language/ }).click(),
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
  { name: "waiting ready", fakes: HOST, reach: (page) => tap(page, "Start session") },
  { name: "waiting guest", fakes: { kind: "guest", session: "waiting" }, opened: INVITE_LINK, reach: async () => {} },
  {
    name: "waiting guest ready",
    fakes: { kind: "guest", session: "waited" },
    opened: INVITE_LINK,
    reach: (page) => page.getByRole("button", { name: "Join" }).waitFor(),
  },
  { name: "session", fakes: HOST, reach: startSession, bubbles: true },
  { name: "session empty", fakes: { kind: "host", session: "empty" }, reach: startSession },
  { name: "session every kind", fakes: { kind: "host", session: "every kind" }, reach: startSession },
  { name: "session lost", fakes: { kind: "host", session: "lost" }, reach: startSession },
  {
    name: "naming card",
    fakes: HOST,
    typed: true,
    reach: async (page, values) => {
      await startSession(page);
      await tap(page, `Rename ${values.voice}`);
    },
  },
  {
    name: "naming card unnamed",
    fakes: { kind: "host", session: "every kind" },
    typed: true,
    reach: async (page) => {
      await startSession(page);
      await tap(page, "Name Voice 3");
    },
  },
  { name: "ended", fakes: HOST_ENDED, reach: startSession },
  { name: "ended no receipt", fakes: { ...HOST_ENDED, receipt: false }, reach: startSession },
  {
    name: "ended guest",
    fakes: { kind: "guest", session: "ended" },
    opened: INVITE_LINK,
    reach: (page) => tap(page, "Join"),
  },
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
    fakes: GUEST,
    opened: INVITE_LINK,
    reach: async () => {},
  },
  { name: "menu", fakes: HOST, reach: openMenu },
  {
    name: "menu session",
    fakes: HOST,
    reach: async (page) => {
      await startSession(page);
      await openMenu(page);
    },
  },
  {
    name: "menu back",
    fakes: HOST,
    reach: async (page) => {
      await openRow(page, "Receipts");
      await settled(page);
      await tap(page, "Back");
    },
  },
  {
    name: "menu closed from a page",
    fakes: HOST,
    reach: async (page) => {
      await openRow(page, "Receipts");
      await settled(page);
      await tap(page, "Close menu");
    },
  },
  {
    name: "menu session grown down",
    fakes: HOST,
    reach: async (page) => {
      await startSession(page);
      await dragMenuToTop(page);
      await openMenu(page);
    },
  },
  {
    name: "menu receipts",
    fakes: HOST,
    reach: async (page) => {
      await openMenu(page);
      await tap(page, "Receipts");
    },
  },
  ...MENU_PAGES,
];

// Where the Invite link shows as its QR code, Share link and Copy link: the waiting card and the menu's Invite people.
const INVITING = VIEWS.filter((view) => view.name === "waiting" || view.name === "menu invite people");
// What the buttons beside the code say.
const BESIDE_THE_CODE = ["Share link", "Copy link"];

let browser: Awaited<ReturnType<typeof webkit.launch>>;

beforeAll(async () => {
  // As scripts/build-phone-page builds it.
  await build({ configFile: "vite.config.ts", logLevel: "error" });
  browser = await webkit.launch();
}, 120_000);

afterAll(async () => {
  await browser?.close();
});

// How far, in any colour channel out of 255, a row must differ from the Bubble's surface to show as a line; the divider
// differs by about 30, and smoothing at its edges by a few.
const DIVIDER_SHOWS = 12;

// Views drawn at once; guessed.
const AT_ONCE = 6;

// What every view shows drawn in every stress state, drawn once on first ask, as drawing them all takes minutes.
let everyDrawing: Promise<Found> | undefined;
const drawnEverywhere = () => {
  everyDrawing ??= drawEvery();
  return everyDrawing;
};
const DRAWING_EVERY = 10 * 60_000;

describe("Every place and pop-up, in every stress state", () => {
  test("shows every word whole", { timeout: DRAWING_EVERY }, async () => {
    expect((await drawnEverywhere()).cut.join("\n")).toBe("");
  });

  test("lets nothing behind the pop-up on top be reached", { timeout: DRAWING_EVERY }, async () => {
    expect((await drawnEverywhere()).reachable.join("\n")).toBe("");
  });

  test("draws each Bubble's divider", { timeout: DRAWING_EVERY }, async () => {
    expect((await drawnEverywhere()).dividerless.join("\n")).toBe("");
  });
});

describe("The Invite link's QR code, on the waiting card and the menu's Invite people", () => {
  test("reads as the Invite link in light and dark, at the default and the largest text size", {
    timeout: 3 * 60_000,
  }, async () => {
    const states = [false, true].flatMap((dark) =>
      [AT_REST.textSize, LARGEST_TEXT].map((textSize) => ({ ...AT_REST, name: `${dark} ${textSize}`, dark, textSize })),
    );
    const drawings = INVITING.flatMap((view) => states.map((state) => ({ view, state })));

    const read = await Promise.all(drawings.map(({ view, state }) => drawn(view, state, qrRead)));

    expect(read.map((code) => code?.text ?? null)).toEqual(drawings.map(() => `${PAGE}${INVITE_LINK}`));
  });

  test("shows whole, with four modules of quiet space around it that nothing covers, as it first opens", {
    timeout: 3 * 60_000,
  }, async () => {
    const states = [
      AT_REST,
      { ...AT_REST, name: "largest text", textSize: LARGEST_TEXT },
      { ...AT_REST, name: "smallest phone", phone: "iPhone SE" },
    ] as const;
    const drawings = INVITING.flatMap((view) => states.map((state) => ({ view, state })));

    const covered = await Promise.all(
      drawings.map(({ view, state }) =>
        drawn(view, state, async (page) => {
          const code = await qrRead(page);
          const found = code === null ? ["it can't be read"] : await page.evaluate(coveringQuietZone, code.zone);
          return found.map((each) => `${view.name} -- ${state.name}: ${each}`);
        }),
      ),
    );

    expect(covered.flat().join("\n")).toBe("");
  });

  test("has Share link and Copy link shown beside it on an iPhone 15 Pro, with no scrolling", {
    timeout: 2 * 60_000,
  }, async () => {
    const states = [AT_REST, { ...AT_REST, name: "largest text", textSize: LARGEST_TEXT }] as const;
    const drawings = INVITING.flatMap((view) => states.map((state) => ({ view, state })));

    const hidden = await Promise.all(
      drawings.map(({ view, state }) =>
        drawn(view, state, async (page) => {
          const unseen = await page.evaluate(notWhollyShown, BESIDE_THE_CODE);
          return unseen.map((label) => `${view.name} -- ${state.name}: ${label}`);
        }),
      ),
    );

    expect(hidden.flat()).toEqual([]);
  });
});

describe("Naming", () => {
  test("tapping a Bubble's words opens no naming card, and tapping its Voice's circle does, anywhere in a full tap's square", {
    timeout: 60_000,
  }, async () => {
    const context = await browser.newContext({ ...devices[AT_REST.phone] });
    try {
      const page = await context.newPage();
      await servedWithFakes(context, HOST, TYPICAL);
      await page.addInitScript(phoneSettings, { textSize: AT_REST.textSize });
      await page.goto(PAGE);
      await settled(page);
      await startSession(page);
      await settled(page);

      await page
        .getByText(TYPICAL.said[0] ?? "", { exact: true })
        .first()
        .click();
      await settled(page);
      const afterWords = await page.getByRole("dialog").count();
      const circle = page.getByRole("button", { name: `Rename ${TYPICAL.voice}`, exact: true }).first();
      const at = await circle.boundingBox();
      if (at === null) {
        throw new Error("The first Voice's circle is drawn");
      }
      // A corner of the square a tap must reach, Apple's least, centred on the circle and drawn larger than it.
      const reach = TAP_MIN / 2 - 1;
      await page.mouse.click(at.x + at.width / 2 - reach, at.y + at.height / 2 + reach);
      await settled(page);

      expect(afterWords).toBe(0);
      expect(await page.getByRole("dialog", { name: "Who is this?" }).getByRole("textbox").inputValue()).toBe(
        TYPICAL.voice,
      );
    } finally {
      await context.close();
    }
  });
});

describe("Reduce Motion", () => {
  test("stills every motion timing the page has", async () => {
    const context = await browser.newContext({ ...devices[AT_REST.phone], reducedMotion: "reduce" });
    try {
      const page = await context.newPage();
      await servedWithFakes(context, { kind: "signed_out" }, TYPICAL);
      await page.goto(PAGE);
      // Every motion timing the page's style sheets name, and those still moving under Reduce Motion.
      const { timings, moving } = await page.evaluate(() => {
        const named = new Set<string>();
        const visit = (rules: CSSRuleList) => {
          for (const rule of rules) {
            if (rule instanceof CSSStyleRule) {
              for (const name of [...rule.style].filter((each) => each.startsWith("--motion-"))) {
                named.add(name);
              }
            }
            if (rule instanceof CSSGroupingRule) {
              visit(rule.cssRules);
            }
          }
        };
        for (const sheet of document.styleSheets) {
          visit(sheet.cssRules);
        }
        const root = getComputedStyle(document.documentElement);
        return {
          timings: [...named],
          moving: [...named].filter((name) => root.getPropertyValue(name).trim() !== "0s"),
        };
      });

      expect(timings).toContain("--motion-rise");
      expect(moving).toEqual([]);
    } finally {
      await context.close();
    }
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
    { ...AT_REST, name: "reduce motion", reduceMotion: true },
  ];
}

// What the views drawn show, each breach by the view and state it is drawn in: each run of words cut off and what cut
// it off, each control reached behind a pop-up, and each view whose Bubble's divider doesn't show.
interface Found {
  readonly cut: readonly string[];
  readonly reachable: readonly string[];
  readonly dividerless: readonly string[];
}

// Draws every view in every stress state, a few at once, picturing each for a person to look at.
async function drawEvery(): Promise<Found> {
  const found = { cut: [] as string[], reachable: [] as string[], dividerless: [] as string[] };
  const waiting = [...VIEWS];
  const drawer = async () => {
    for (let view = waiting.shift(); view !== undefined; view = waiting.shift()) {
      for (const state of statesOf(view)) {
        const one = await foundWhenDrawn(view, state);
        const named = (each: string) => `${view.name} -- ${state.name}: ${each}`;
        found.cut.push(...one.cut.map(named));
        found.reachable.push(...one.reachable.map(named));
        found.dividerless.push(...one.dividerless.map(named));
      }
    }
  };
  await Promise.all(Array.from({ length: AT_ONCE }, drawer));
  return { cut: found.cut.sort(), reachable: found.reachable.sort(), dividerless: found.dividerless.sort() };
}

// Draws `view` in `state`, pictures it for a person to look at, and gives what it shows that breaks a rule.
async function foundWhenDrawn(view: View, state: State): Promise<Found> {
  const none = { cut: [], reachable: [], dividerless: [] };
  return await drawn(view, state, async (page) => {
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
        return none;
      }
      await settled(page);
    }
    await page.screenshot({ path: `${SHOTS}/${view.name} -- ${state.name}.png` });
    return {
      cut: (await page.evaluate(cutOff)).map((words) => `"${words}`),
      reachable: (await page.evaluate(reachableBehind)).map((control) => `${control} can be reached`),
      dividerless: view.bubbles && !(await dividerShown(page, state.values)) ? ["a Bubble's divider isn't drawn"] : [],
    };
  });
}

// Draws `view` in `state` and gives what `look` finds on the page drawn.
async function drawn<Found>(view: View, state: State, look: (page: Page) => Promise<Found>): Promise<Found> {
  const context = await browser.newContext({
    ...devices[state.phone],
    colorScheme: state.dark ? "dark" : "light",
    reducedMotion: state.reduceMotion ? "reduce" : "no-preference",
  });
  try {
    const page = await context.newPage();
    await servedWithFakes(context, view.fakes, state.values);
    await page.addInitScript(phoneSettings, { textSize: state.textSize });
    await page.goto(PAGE + (view.opened ?? "/"));
    await settled(page);
    await view.reach(page, state.values);
    await settled(page);
    return await look(page);
  } finally {
    await context.close();
  }
}

// The quiet space a phone's camera needs around a QR code, in modules, as the QR code's standard (ISO/IEC 18004) asks.
const QUIET_MODULES = 4;

/** A box on the page, in CSS pixels from its top left. */
interface Box {
  readonly x: number;
  readonly y: number;
  readonly width: number;
  readonly height: number;
}

// What the QR code drawn on `page` says, read from a picture of the screen as a phone's camera reads it, light on dark
// too, and the box on the page its quiet space must fill, the code and four modules around it; null if it can't be read.
async function qrRead(page: Page): Promise<{ readonly text: string; readonly zone: Box } | null> {
  const picture = await page.screenshot();
  await page.addScriptTag({ path: QR_READER });
  const read = await page.evaluate(async (png) => {
    const drawn = await createImageBitmap(await (await fetch(`data:image/png;base64,${png}`)).blob());
    const canvas = new OffscreenCanvas(drawn.width, drawn.height);
    const look = canvas.getContext("2d");
    if (look === null) {
      throw new Error("A canvas always draws in 2D");
    }
    look.drawImage(drawn, 0, 0);
    const { data, width, height } = look.getImageData(0, 0, drawn.width, drawn.height);
    const found = (window as unknown as { jsQR: typeof jsQR }).jsQR(data, width, height, {
      inversionAttempts: "attemptBoth",
    });
    return found === null ? null : { text: found.data, version: found.version, at: found.location, width };
  }, picture.toString("base64"));
  if (read === null) {
    return null;
  }
  // The picture's pixels per CSS pixel, and the code's corners on the page; a version's code is 17 + 4 × it modules wide.
  const scale = read.width / (page.viewportSize()?.width ?? read.width);
  const left = read.at.topLeftCorner.x / scale;
  const top = read.at.topLeftCorner.y / scale;
  const right = read.at.bottomRightCorner.x / scale;
  const bottom = read.at.bottomRightCorner.y / scale;
  const quiet = (QUIET_MODULES * (right - left)) / (17 + 4 * read.version);
  return {
    text: read.text,
    zone: { x: left - quiet, y: top - quiet, width: right - left + 2 * quiet, height: bottom - top + 2 * quiet },
  };
}

// Run in the page: what covers the QR code or its quiet space, `zone`, or reaches into it, each once. Only the code
// itself and the surface it is drawn on, up to that surface's edge, may be there; the surface is the first box around
// the code with a colour of its own, which shows through the code's see-through squares.
function coveringQuietZone(zone: Box): string[] {
  const code = document.querySelector('[aria-label="QR code of the Invite link"]');
  if (code === null) {
    return ["no QR code is drawn"];
  }
  const own: Element[] = [];
  for (let at = code.parentElement; at !== null; at = at.parentElement) {
    own.push(at);
    if (getComputedStyle(at).backgroundColor !== "rgba(0, 0, 0, 0)") {
      break;
    }
  }
  const found = new Set<string>();
  // Points two CSS pixels apart, closer than the smallest button or edge that could reach in.
  for (let y = zone.y; y <= zone.y + zone.height; y += 2) {
    for (let x = zone.x; x <= zone.x + zone.width; x += 2) {
      const there = document.elementFromPoint(x, y);
      if (there === null) {
        found.add("its quiet space runs off the screen");
      } else if (!(code.contains(there) || own.includes(there))) {
        const button = there.closest("button");
        const name = button?.getAttribute("aria-label") ?? button?.textContent ?? there.className;
        found.add(`${name || there.tagName.toLowerCase()} is in it or its quiet space`);
      }
    }
  }
  return [...found];
}

// Run in the page: each button saying one of `labels` not wholly shown as the page first draws it: off the screen, or
// past the edge of what scrolls it.
function notWhollyShown(labels: readonly string[]): string[] {
  const buttons = [...document.querySelectorAll("button")];
  return labels.filter((label) => {
    const button = buttons.find((each) => each.textContent?.trim() === label && each.closest("[inert]") === null);
    if (button === undefined) {
      return true;
    }
    const at = button.getBoundingClientRect();
    const within = (box: { left: number; top: number; right: number; bottom: number }) =>
      at.left >= box.left - 1 && at.top >= box.top - 1 && at.right <= box.right + 1 && at.bottom <= box.bottom + 1;
    if (!within({ left: 0, top: 0, right: innerWidth, bottom: innerHeight })) {
      return true;
    }
    for (let holder = button.parentElement; holder !== null; holder = holder.parentElement) {
      if (getComputedStyle(holder).overflowY !== "visible" && !within(holder.getBoundingClientRect())) {
        return true;
      }
    }
    return false;
  });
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
  // Still getting a GPU, 40% of the way through the start-up recent ones took.
  const gettingAGpu: StartProgress = { kind: "getting_a_gpu", expected_seconds: 120, elapsed_seconds: 48 };
  const progress: StartProgress =
    fakes.kind !== "signed_out" && fakes.session === "waiting"
      ? gettingAGpu
      : fakes.kind === "guest"
        ? { kind: "guest_way_in", session_address: SESSION, invite: "the-invite" }
        : { kind: "way_in", session_address: SESSION, host_pass: "the-host-pass" };
  // A Guest who waited is told the session is getting a GPU first, then let in when the page asks again.
  let waited = !(fakes.kind === "guest" && fakes.session === "waited");
  const answers: Readonly<Record<string, object>> = {
    "/account": fakes.kind === "host" ? signedIn : signedOut,
    "/groups": groups,
    "/sessions":
      fakes.kind === "host" && fakes.session === "busy"
        ? ({ kind: "all_rooms_busy" } satisfies AllRoomsBusy)
        : starting,
    "/sessions/progress": progress,
    "/sessions/receipt":
      fakes.kind === "host" && fakes.receipt === false
        ? ({ kind: "receipt_not_yet" } satisfies ReceiptNotYet)
        : ({ kind: "receipt_kept", receipt } satisfies ReceiptKept),
  };
  // Google's sign-in script is outside what is drawn here; without it, its button's space stays empty.
  await context.route("https://accounts.google.com/**", (route) => route.abort());
  await context.route(`${PAGE}/**`, (route) => {
    const path = new URL(route.request().url()).pathname;
    if (route.request().method() === "POST") {
      const answer = path === "/sessions/progress" && !waited ? gettingAGpu : answers[path];
      waited ||= path === "/sessions/progress";
      return answer === undefined ? route.fulfill({ status: 404 }) : route.fulfill({ json: answer });
    }
    return route.fulfill({ path: `${PAGE_FILES}${path === "/" ? "/index.html" : path}` });
  });
  // The session tells a Phone it is in at once, and what was said once its mic is on; a lost one then stops letting
  // the Phone in.
  let phone: ((message: ToPhone) => void) | null = null;
  let phoneSocket: WebSocketRoute | null = null;
  await context.routeWebSocket(/^wss:\/\/session\.voicewell\.test\//, (socket) => {
    const said = (message: ToPhone) => socket.send(JSON.stringify(message));
    if (new URL(socket.url()).pathname === "/phone") {
      phone = said;
      phoneSocket = socket;
      said(
        fakes.kind === "guest"
          ? ({ kind: "guests_phone", audio_path: "/audio", group_name: values.group } satisfies GuestsPhone)
          : ({
              kind: "hosts_phone",
              invite: "the-invite",
              audio_path: "/audio",
              group_name: values.group,
            } satisfies HostsPhone),
      );
    } else if (phone !== null) {
      saySession(phone, fakes, values);
      if (fakes.kind === "host" && fakes.session === "lost") {
        void phoneSocket?.close({ code: NOT_LET_IN });
      }
    }
  });
}

// What a session tells a Phone once its mic is on: what `fakes` says it holds, and its end if `fakes` says it ended.
function saySession(said: (message: ToPhone) => void, fakes: Fakes, values: Values): void {
  const bubble = (id: number, voice: number, words: string, more: Partial<Bubble> = {}) =>
    said({
      kind: "bubble",
      id,
      voice,
      translated: words.split(" "),
      spoken: [],
      heard: words.split(" "),
      speaking: false,
      not_translated: false,
      ...more,
    });
  if (fakes.kind === "signed_out" || fakes.session === "empty") {
    return;
  }
  said({ kind: "voice_named", voice: 1, name: values.voice });
  said({ kind: "voice_named", voice: 2, name: "Sam" });
  if (fakes.session === "every kind") {
    // A note that someone joined, a Bubble not translated, an unnamed Voice's Partial words still being said, and the
    // first Bubble just corrected.
    const [first = "", second = ""] = values.said;
    said({ kind: "session_languages", spoken: ["en"], here: 1, change: "joined", language: "en", yours: true });
    bubble(1, 1, first);
    said({ kind: "session_languages", spoken: ["en", "ko"], here: 2, change: "joined", language: "ko", yours: false });
    bubble(2, 2, second, { heard: [], not_translated: true });
    bubble(3, 3, second, { translated: first.split(" "), spoken: second.split(" "), speaking: true });
    said({ kind: "voice_changed", was: 1, voice: 1, lines: [] });
    bubble(1, 1, `${first} ${second}`);
    said({ kind: "corrected", lines: [], bubbles: [1] });
    return;
  }
  // Each line said by the two Voices in turn, then a run: the second Voice says the first line again.
  values.said.forEach((words, at) => {
    bubble(at + 1, (at % 2) + 1, words);
  });
  bubble(values.said.length + 1, 2, values.said[0] ?? "");
  if (fakes.session === "ended") {
    said({ kind: "session_ended" });
  }
}

// Whether the first Bubble's divider, between its words and the same words heard beneath, is drawn at least one device
// pixel tall: across most of some row of the picture between the two, it differs from the Bubble around it. True when the Bubble isn't on
// the screen to look at.
async function dividerShown(page: Page, values: Values): Promise<boolean> {
  // Where the words themselves are drawn, apart from any padding or border around them.
  const drawnAt = (element: Element) => {
    const range = document.createRange();
    range.selectNodeContents(element);
    const { x, y, width, height } = range.getBoundingClientRect();
    return { x, y, width, height };
  };
  const said = page.getByText(values.said[0] ?? "", { exact: true });
  const [words, heard] = [await said.nth(0).evaluate(drawnAt), await said.nth(1).evaluate(drawnAt)];
  const screen = page.viewportSize();
  if (screen === null) {
    throw new Error("Every phone a view is drawn on has a screen size");
  }
  const top = words.y + words.height;
  if (top < 0 || heard.y > screen.height) {
    return true;
  }
  const picture = await page.screenshot({ clip: { x: heard.x, y: top, width: heard.width, height: heard.y - top } });
  return await page.evaluate(
    async ({ png, shows }) => {
      const drawn = await createImageBitmap(await (await fetch(`data:image/png;base64,${png}`)).blob());
      const canvas = new OffscreenCanvas(drawn.width, drawn.height);
      const look = canvas.getContext("2d");
      if (look === null) {
        throw new Error("A canvas always draws in 2D");
      }
      look.drawImage(drawn, 0, 0);
      const { data } = look.getImageData(0, 0, drawn.width, drawn.height);
      // Whether most of a row differs from the band's first row, the Bubble's own surface, in some colour channel: a
      // line drawn across, not something floating over part of it.
      const width = drawn.width;
      const isLine = (row: number) => {
        let differing = 0;
        for (let column = 0; column < width; column++) {
          const [at, above] = [(row * width + column) * 4, column * 4];
          const apart = [0, 1, 2].map((channel) => Math.abs((data[at + channel] ?? 0) - (data[above + channel] ?? 0)));
          differing += Math.max(...apart) > shows ? 1 : 0;
        }
        return differing > width / 2;
      };
      return Array.from({ length: drawn.height }, (_, row) => row).some(isLine);
    },
    { png: picture.toString("base64"), shows: DIVIDER_SHOWS },
  );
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

// Waits until the page is drawn as it stands: nothing it moves for a while, such as a menu growing or words typing in
// and the page gliding after them, is still moving, for some frames in a row. What moves for good, such as the Speaking
// cue's pulse and the waiting card's stripes, is left moving, and so is the waiting card's fill, which slides on as it
// fills: it is drawn as it is after a while.
async function settled(page: Page): Promise<void> {
  await page.waitForLoadState("networkidle");
  await page.evaluate(
    ({ still, most }) =>
      new Promise((drawn) => {
        const began = performance.now();
        let last = "";
        let unchanged = 0;
        const look = (now: number) => {
          const moving = document
            .getAnimations()
            .some(
              (motion) =>
                motion.playState === "running" &&
                motion.effect?.getComputedTiming().iterations !== Number.POSITIVE_INFINITY,
            );
          const shown = `${document.body.innerText} ${window.scrollY}`;
          unchanged = shown === last && !moving ? unchanged + 1 : 0;
          last = shown;
          if (unchanged >= still || now - began > most) {
            drawn(null);
          } else {
            requestAnimationFrame(look);
          }
        };
        requestAnimationFrame(look);
      }),
    { still: STILL_FOR, most: MOST_WAIT },
  );
}

// How many frames in a row nothing may move for the page to count as still: a few more than any pause while words
// type in. Guessed.
const STILL_FOR = 6;
// The longest the page is waited for to stand still, in milliseconds: longer than any motion that ends, which the
// waiting card's fill is not.
const MOST_WAIT = 3000;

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

// Every control a tap, a key or VoiceOver can reach behind the pop-up on top, by its name, run in the page: only the
// pop-up's own, the page around it that closes it, and the menu's ✕ may be. Two pop-ups reached at once are named too.
function reachableBehind(): string[] {
  const reached = [...document.querySelectorAll('[aria-modal="true"]')].filter(
    (one) => one.closest("[inert]") === null,
  );
  const top = reached.at(-1);
  if (top === undefined) {
    return [];
  }
  const controls = [...document.querySelectorAll<HTMLElement>("button, input, a[href], [tabindex]")];
  return [
    ...(reached.length > 1 ? ["a second pop-up"] : []),
    ...controls
      .filter((control) => !top.contains(control) && control.closest("[inert]") === null)
      .map((control) => control.getAttribute("aria-label") ?? control.textContent?.trim() ?? control.tagName)
      .filter((name) => name !== "Close" && name !== "Close menu"),
  ];
}

// Run in the page: each run of words shown cut off, by an ellipsis, by the edge of what holds it or by the screen's
// edge, with what cut it off. Words covered by what floats over them are judged, not found here, as the floating menu
// button may cover words for a moment (DESIGN_STANDARDS.md, No words are ever cut off).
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
    // Words written to end in an ellipsis read as cut off, whatever their room.
    if (words.includes("…") || words.includes("...")) {
      cut.add(`${words.slice(0, 60)}", written with an ellipsis`);
    }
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

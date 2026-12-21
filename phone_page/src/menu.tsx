// The one menu, on every place of the Phone page: a round button the reader drags anywhere, which docks to the nearer
// side edge; tapped, it grows toward the middle of the screen into its menu, a pop-up whose ✕ is the button, and a
// row's own page grows from that row over it. It only draws and moves; what it shows and what a tap does come from the
// place using it. Its look is menu.css.
import { type ReactNode, useCallback, useEffect, useRef, useState } from "react";
import { CloseIcon, MenuIcon } from "./icons";
import { type Timed, useChanged } from "./motion";
import { type Placed, PopUp, useKept } from "./parts";
import type { MenuPlace } from "./pure_piece";
import { tokenNumber } from "./token_values";
import "./menu.css";

/** A point on screen, in CSS pixels from its top left: where the button's top left corner is. */
export interface Point {
  readonly x: number;
  readonly y: number;
}

/**
 * The room the menu moves in: its size, the phone's safe area at each edge (the clock and the home-swipe bar), and,
 * from the tokens, the margin it keeps from them, the button's size and the open menu's width.
 */
export interface Room {
  readonly width: number;
  readonly height: number;
  readonly safe: { readonly top: number; readonly right: number; readonly bottom: number; readonly left: number };
  readonly margin: number;
  readonly button: number;
  readonly menuWidth: number;
}

/** `at`, moved as little as it takes to sit inside the safe area, the margin in from it. */
function within(at: Point, room: Room): Point {
  return {
    x: Math.min(Math.max(at.x, room.safe.left + room.margin), room.width - room.safe.right - room.margin - room.button),
    y: Math.min(
      Math.max(at.y, room.safe.top + room.margin),
      room.height - room.safe.bottom - room.margin - room.button,
    ),
  };
}

// Whether the button at `at` is on the left half of `room`.
function onLeft(at: Point, room: Room): boolean {
  return at.x + room.button / 2 < room.width / 2;
}

/** `at`, docked to the nearer side edge, never into the clock area or onto the home-swipe bar. */
export function docked(at: Point, room: Room): Point {
  return within({ x: onLeft(at, room) ? 0 : room.width, y: at.y }, room);
}

// How far down the screen the button starts: two-thirds, near where a thumb holding the phone rests, to the
// thousandth, as a named number can't be a sum; guessed.
const FIRST_PLACE_DOWN = 0.667;

/** Where the button starts on a phone that kept none: on the right, two-thirds down. */
function firstPlace(room: Room): Point {
  return docked({ x: room.width, y: room.height * FIRST_PLACE_DOWN - room.button / 2 }, room);
}

/**
 * Where the open menu, or a row's own page, sits with its button at `at`: as tall as the content `wanted` allows,
 * growing toward the middle of the screen, sideways from the edge it is docked at and up or down toward the larger
 * room. Its corner at the button is kept clear for the button, its ✕: grown up, a strip at its bottom nothing scrolls into.
 */
function menuPlaced(at: Point, room: Room, wanted: { readonly height: number }): Placed {
  const width = Math.min(room.menuWidth, room.width - room.safe.left - room.safe.right - 2 * room.margin);
  const onRight = !onLeft(at, room);
  const roomDown = room.height - room.safe.bottom - room.margin - at.y;
  const roomUp = at.y + room.button - room.safe.top - room.margin;
  const wantedUp = wanted.height + room.button;
  // It opens toward the middle, unless it fits only the other way, or has more room the other way.
  const fitsUp = wantedUp <= roomUp || roomUp >= roomDown;
  const fitsDown = wanted.height <= roomDown || roomDown >= roomUp;
  const up = at.y + room.button / 2 >= room.height / 2 ? fitsUp : !fitsDown;
  const height = Math.min(up ? wantedUp : Math.max(wanted.height, room.button), up ? roomUp : roomDown);
  return {
    left: onRight ? at.x + room.button - width : at.x,
    top: up ? at.y + room.button - height : at.y,
    width,
    height,
    scrollsPast: up ? height - room.button : height,
    clear: `${up ? "bottom" : "top"}-${onRight ? "right" : "left"}`,
  };
}

// The button's `kept` place in `room`, or its first place if none was kept.
function keptIn(room: Room, kept: MenuPlace | null): Point {
  return kept === null ? firstPlace(room) : docked({ x: kept.side === "left" ? 0 : room.width, y: kept.y }, room);
}

// The room the screen gives the menu now: its safe area measured with a hidden probe that menu.css sizes from the
// phone's safe area and the tokens, as are the margin, the button and the open menu's width.
function screenRoom(): Room {
  const element = document.createElement("div");
  element.className = "menu-probe";
  document.body.append(element);
  const probe = getComputedStyle(element);
  const room = {
    width: document.documentElement.clientWidth,
    height: tokenNumber(document.documentElement, "--visible-height"),
    safe: {
      top: px(probe.paddingTop),
      right: px(probe.paddingRight),
      bottom: px(probe.paddingBottom),
      left: px(probe.paddingLeft),
    },
    margin: px(probe.marginLeft),
    button: px(probe.height),
    menuWidth: px(probe.width),
  };
  element.remove();
  return room;
}

function px(value: string): number {
  return Number.parseFloat(value) || 0;
}

// How a layer of the button's look fades in or out as it turns into the ✕, lifts or rings.
const LAYER_FADES: Timed = { lasts: "--motion-fade-in", waits: [], eases: "gently" };

// One layer of the button's look, its face or one of its shadows, fading in or out as `changes` change.
function Layer({ className, changes }: { readonly className: string; readonly changes: readonly unknown[] }) {
  const layer = useRef<HTMLSpanElement>(null);
  useChanged(layer, ["opacity"], LAYER_FADES, changes);
  return <span className={`menu-layer ${className}`} ref={layer} aria-hidden="true" />;
}

// How the button docks once let go: springily.
const DOCKS: Timed = { lasts: "--motion-grow", waits: [], eases: "springy" };

// How far a press moves before it is a drag rather than a tap, in CSS pixels. Guessed.
const DRAG_FROM = 6;

/** What the open menu shows on one pop-up: its title over its content. */
export interface MenuPop {
  readonly title: string;
  readonly children: ReactNode;
}

/**
 * The one menu, `open` or not, starting at the place `kept`, if any, handing each place it docks at to `keep`, ringed
 * while `recording`. Open, it shows its `rows`, and over them a row's own `page`, grown from the row it names, with
 * Back, which is `back`. Its button is `tapped`, a tap outside is `left`. Each keeps what it shows while closing.
 */
export function Menu({
  open,
  recording,
  kept,
  keep,
  rows,
  page,
  back,
  tapped,
  left,
}: {
  readonly open: boolean;
  readonly recording: boolean;
  readonly kept: MenuPlace | null;
  readonly keep: (place: MenuPlace) => void;
  readonly rows: MenuPop;
  readonly page: (MenuPop & { readonly key: string; readonly from: HTMLElement }) | null;
  readonly back: () => void;
  readonly tapped: () => void;
  readonly left: () => void;
}) {
  const [room, setRoom] = useState(screenRoom);
  const [at, setAt] = useState(() => keptIn(screenRoom(), kept));
  const [dragging, setDragging] = useState(false);
  const [button, setButton] = useState<HTMLButtonElement | null>(null);
  const drawn = useRef<HTMLButtonElement | null>(null);
  const drawnAs = useCallback((element: HTMLButtonElement | null) => {
    drawn.current = element;
    setButton(element);
  }, []);
  // Dragged, it follows the finger at once; let go, it docks springily.
  useChanged(drawn, ["transform"], dragging ? null : DOCKS, [at.x, at.y, dragging]);
  const turns = [open, recording, dragging];
  const press = useRef<{ readonly start: Point; readonly from: Point; moved: boolean } | null>(null);
  const [rowsShown, rowsGone, rowsTimes] = useKept(open ? rows : null);
  const [pageShown, pageGone, pageTimes] = useKept(open ? page : null);
  // How tall the rows want to be: a row's own page is at least as tall, so it covers them.
  const rowsWanted = useRef(0);
  const rowsPlaced = (wanted: { readonly height: number }) => {
    rowsWanted.current = wanted.height;
    return menuPlaced(at, room, wanted);
  };
  const pagePlaced = (wanted: { readonly height: number }) =>
    menuPlaced(at, room, { height: Math.max(wanted.height, rowsWanted.current) });

  useEffect(() => {
    if (!dragging) {
      keep({ side: onLeft(at, room) ? "left" : "right", y: at.y });
    }
  }, [at, dragging, room, keep]);

  // Turned or resized, the screen gives new room, and the button docks again inside it.
  useEffect(() => {
    const resized = () => {
      const now = screenRoom();
      setRoom(now);
      setAt((was) => docked(was, now));
    };
    window.addEventListener("resize", resized);
    window.visualViewport?.addEventListener("resize", resized);
    return () => {
      window.removeEventListener("resize", resized);
      window.visualViewport?.removeEventListener("resize", resized);
    };
  }, []);

  return (
    <>
      <button
        type="button"
        className="menu-button"
        ref={drawnAs}
        data-dragged={dragging}
        data-recording={recording}
        // biome-ignore lint/style/noInlineStyles: only where the reader put the button, known as the page runs.
        style={{ transform: `translate(${at.x}px, ${at.y}px)` }}
        aria-label={open ? "Close menu" : "Menu"}
        aria-expanded={open}
        onPointerDown={(event) => {
          event.currentTarget.setPointerCapture(event.pointerId);
          press.current = { start: { x: event.clientX, y: event.clientY }, from: at, moved: false };
        }}
        onPointerMove={(event) => {
          const pressed = press.current;
          if (pressed === null) {
            return;
          }
          const across = event.clientX - pressed.start.x;
          const down = event.clientY - pressed.start.y;
          // Open, the menu stays put; closed, a press that moves far enough drags the button.
          if (!pressed.moved && (open || Math.hypot(across, down) < DRAG_FROM)) {
            return;
          }
          if (!pressed.moved) {
            pressed.moved = true;
            setDragging(true);
          }
          setAt(within({ x: pressed.from.x + across, y: pressed.from.y + down }, room));
        }}
        onPointerUp={() => {
          const pressed = press.current;
          press.current = null;
          if (pressed === null) {
            return;
          }
          if (pressed.moved) {
            setDragging(false);
            setAt((was) => docked(was, room));
          } else {
            tapped();
          }
        }}
        onPointerCancel={() => {
          if (press.current?.moved) {
            setDragging(false);
            setAt((was) => docked(was, room));
          }
          press.current = null;
        }}
        // A keyboard's Enter or Space taps the button with no pointer; a pointer's tap was handled as it lifted.
        onClick={(event) => {
          if (event.detail === 0) {
            tapped();
          }
        }}
      >
        <Layer className="menu-raised" changes={turns} />
        <Layer className="menu-dragged" changes={turns} />
        <Layer className="menu-ring" changes={turns} />
        <Layer className="menu-face" changes={turns} />
        {open ? <CloseIcon /> : <MenuIcon />}
      </button>
      {button === null || rowsShown === null ? null : (
        <PopUp
          key={rowsTimes}
          from={button}
          open={open}
          placed={rowsPlaced}
          title={rowsShown.title}
          back={null}
          veiled
          alsoLive={button}
          left={left}
          closed={rowsGone}
        >
          {rowsShown.children}
        </PopUp>
      )}
      {button === null || pageShown === null ? null : (
        <PopUp
          key={`${pageShown.key} ${pageTimes}`}
          // Back shrinks it into its row; closing the menu, into the button, with the rows under it.
          from={open ? pageShown.from : button}
          open={page !== null && open}
          placed={pagePlaced}
          title={pageShown.title}
          back={back}
          veiled={false}
          alsoLive={button}
          left={left}
          closed={pageGone}
        >
          {pageShown.children}
        </PopUp>
      )}
    </>
  );
}

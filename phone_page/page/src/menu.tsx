// The one menu, on every place of the Phone page: a round button the reader drags anywhere, which docks to the nearer
// side edge; tapped, it grows toward the middle of the screen into its menu, a pop-up whose ✕ is the button, and a
// row's own page grows from that row over it. It only draws and moves; what it shows and what a tap does come from the
// place using it. Its look is menu.css.
import { type ReactNode, useEffect, useRef, useState } from "react";
import { CloseIcon, MenuIcon, MicIcon } from "./icons";
import { type Timed, useChanged } from "./motion";
import { grownFrom, type Placed, PopUp, type PopUpPage, type Shown, useKept } from "./pop_up";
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

// Where the button sits until the reader drags it: at the bottom right, near a thumb holding the phone. No place keeps
// room for it, there or where it is dragged: it may lie over what a place shows.
function firstPlace(room: Room): Point {
  return within({ x: room.width, y: room.height }, room);
}

/**
 * Where the open menu, or a row's own page, sits with its button at `at`: as tall as the content `wanted` allows,
 * growing toward the larger room, its corner at the button kept clear for the button's ✕.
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

// One layer of the button's look, its face, one of its shadows or its mic mark, fading in or out as `changes` change.
function Layer({
  className,
  changes,
  children,
}: {
  readonly className: string;
  readonly changes: readonly unknown[];
  readonly children?: ReactNode;
}) {
  const layer = useRef<HTMLSpanElement>(null);
  useChanged(layer, ["opacity"], LAYER_FADES, changes);
  return (
    <span className={`menu-layer ${className}`} ref={layer} aria-hidden="true">
      {children}
    </span>
  );
}

// How the button docks once let go: springily.
const DOCKS: Timed = { lasts: "--motion-grow", waits: [], eases: "springy" };

// How far a press moves before it is a drag rather than a tap, in CSS pixels. Guessed.
const DRAG_FROM = 6;

// The name a pop-up grows from the menu's button by.
const BUTTON = "menu";

/**
 * The one menu, docked at `kept`, clear of the page if null, each new dock handed to `keep`, showing the mic is on while
 * `recording`. While `open` it shows `rows`, a `page` over them; its button is `tapped`, a tap outside `left`.
 */
export function Menu({
  open,
  recording,
  kept,
  keep,
  rows,
  page,
  tapped,
  left,
}: {
  readonly open: boolean;
  readonly recording: boolean;
  readonly kept: MenuPlace | null;
  readonly keep: (place: MenuPlace) => void;
  readonly rows: Shown;
  readonly page: PopUpPage | null;
  readonly tapped: () => void;
  readonly left: () => void;
}) {
  const [room, setRoom] = useState(screenRoom);
  // Where the reader dragged the button to, and null until they do.
  const [dragged, setDragged] = useState<Point | null>(() =>
    kept === null ? null : { x: kept.side === "left" ? 0 : room.width, y: kept.y },
  );
  const [dragging, setDragging] = useState(false);
  // Turned or resized, or under the keyboard, the screen gives new room, and the button docks again inside it.
  const at = dragged === null ? firstPlace(room) : dragging ? dragged : docked(dragged, room);
  const drawn = useRef<HTMLButtonElement>(null);
  // Dragged, it follows the finger at once; let go, it docks springily.
  useChanged(drawn, ["transform"], dragging ? null : DOCKS, [at.x, at.y, dragging]);
  const turns = [open, recording, dragging];
  const press = useRef<{ readonly start: Point; readonly from: Point; moved: boolean } | null>(null);
  const [rowsShown, rowsGone, rowsTimes] = useKept(open ? rows : null);

  useEffect(() => {
    if (dragged !== null && !dragging) {
      keep({ side: onLeft(dragged, room) ? "left" : "right", y: dragged.y });
    }
  }, [dragged, dragging, room, keep]);

  useEffect(() => {
    const resized = () => setRoom(screenRoom());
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
        ref={drawn}
        {...grownFrom(BUTTON)}
        data-over={rowsShown !== null}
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
          setDragged(within({ x: pressed.from.x + across, y: pressed.from.y + down }, room));
        }}
        onPointerUp={() => {
          const pressed = press.current;
          press.current = null;
          if (pressed === null) {
            return;
          }
          if (pressed.moved) {
            setDragging(false);
          } else {
            tapped();
          }
        }}
        onPointerCancel={() => {
          if (press.current?.moved) {
            setDragging(false);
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
        <Layer className="menu-mic" changes={turns}>
          <MicIcon />
        </Layer>
      </button>
      {rowsShown === null ? null : (
        <PopUp
          key={rowsTimes}
          from={BUTTON}
          open={open}
          placed={(wanted) => menuPlaced(at, room, wanted)}
          title={rowsShown.title}
          page={page}
          alsoLive={BUTTON}
          left={left}
          closed={rowsGone}
        >
          {rowsShown.children}
        </PopUp>
      )}
    </>
  );
}

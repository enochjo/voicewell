// The one menu, on every place of the Phone page: a round button the reader drags anywhere, which docks to the nearer
// side edge; tapped, it grows toward the middle of the screen into its menu as one shape, its ✕ where the button was.
// It only draws and moves; what it shows and what a tap does come from the place using it. Its look is menu.css.
import { type ReactNode, useEffect, useLayoutEffect, useRef, useState } from "react";
import { BackIcon, CloseIcon, MenuIcon } from "./icons";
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

/** Where the button starts on a phone that kept none: on the right, two-thirds down. */
export function firstPlace(room: Room): Point {
  return docked({ x: room.width, y: (room.height * 2) / 3 - room.button / 2 }, room);
}

/**
 * The menu's shape with its button at `at`: closed, the button; open, as tall as its `content` allows, growing toward
 * the middle of the screen, sideways from the edge it is docked at and up or down toward the larger room.
 */
function shapeOf(at: Point, room: Room, open: boolean, content: number) {
  const width = Math.min(room.menuWidth, room.width - room.safe.left - room.safe.right - 2 * room.margin);
  const onRight = !onLeft(at, room);
  const roomDown = room.height - room.safe.bottom - room.margin - at.y;
  const roomUp = at.y + room.button - room.safe.top - room.margin;
  const wanted = Math.max(content, room.button);
  // It opens toward the middle, unless it fits only the other way, or has more room the other way.
  const fitsUp = wanted <= roomUp || roomUp >= roomDown;
  const fitsDown = wanted <= roomDown || roomDown >= roomUp;
  const up = at.y + room.button / 2 >= room.height / 2 ? fitsUp : !fitsDown;
  const tallest = up ? roomUp : roomDown;
  const height = Math.min(wanted, tallest);
  const box = open
    ? { left: onRight ? at.x + room.button - width : at.x, top: up ? at.y + room.button - height : at.y, width, height }
    : { left: at.x, top: at.y, width: room.button, height: room.button };
  return { box, up, onRight, width, tallest };
}

/**
 * What the menu's shape is doing: resting as its button, being dragged, open, or closing back into its button.
 */
export type MenuMoment = "resting" | "dragged" | "open" | "closing";

/**
 * The menu's shape at `at` in `room`, drawn at `moment`, ringed while `recording`; open, it shows `children` under
 * `title`, with a back arrow while `back` is given. The button hands its presses to `press`.
 */
export function MenuShape({
  at,
  room,
  moment,
  recording,
  title,
  back,
  press,
  children,
}: {
  readonly at: Point;
  readonly room: Room;
  readonly moment: MenuMoment;
  readonly recording: boolean;
  readonly title: string;
  readonly back: (() => void) | null;
  readonly press: {
    readonly onPointerDown?: (event: React.PointerEvent<HTMLButtonElement>) => void;
    readonly onPointerMove?: (event: React.PointerEvent<HTMLButtonElement>) => void;
    readonly onPointerUp?: (event: React.PointerEvent<HTMLButtonElement>) => void;
    readonly onPointerCancel?: (event: React.PointerEvent<HTMLButtonElement>) => void;
    readonly onClick?: (event: React.MouseEvent<HTMLButtonElement>) => void;
  };
  readonly children: ReactNode;
}) {
  const content = useRef<HTMLDivElement>(null);
  const [tall, setTall] = useState(0);
  useLayoutEffect(() => {
    const element = content.current;
    if (element === null) {
      return;
    }
    setTall(element.offsetHeight);
    const measured = new ResizeObserver(() => setTall(element.offsetHeight));
    measured.observe(element);
    return () => measured.disconnect();
  }, []);
  const open = moment === "open";
  const { box, up, onRight, width, tallest } = shapeOf(at, room, open, tall);
  // The inside and the button keep to the corner the button is at, so the ✕ stays where the button was.
  const pinned = { [up ? "bottom" : "top"]: 0, [onRight ? "right" : "left"]: 0 };
  return (
    <div
      className="menu-shape"
      data-moment={moment}
      data-up={up}
      data-on-right={onRight}
      data-recording={recording}
      // biome-ignore lint/style/noInlineStyles: only where the reader put the button and how far it has grown, known as the page runs.
      style={box}
    >
      <div
        className="menu-inside"
        inert={!open}
        // biome-ignore lint/style/noInlineStyles: only the corner the menu grows from and the room it has, known as the page runs.
        style={{ ...pinned, width, maxHeight: tallest }}
      >
        <div className="menu-content" ref={content}>
          <div className="menu-title-row">
            {back === null ? null : (
              <button type="button" className="menu-back" aria-label="Back" onClick={back}>
                <BackIcon />
              </button>
            )}
            <span className="menu-title">{title}</span>
          </div>
          <div className="menu-body">{children}</div>
        </div>
      </div>
      <button
        type="button"
        className="menu-button"
        // biome-ignore lint/style/noInlineStyles: only the corner the button keeps as the menu grows, known as the page runs.
        style={pinned}
        aria-label={open ? "Close menu" : "Menu"}
        aria-expanded={open}
        {...press}
      >
        {open ? <CloseIcon /> : <MenuIcon />}
      </button>
    </div>
  );
}

// The button's `kept` place in `room`, or its first place if none was kept.
function keptIn(room: Room, kept: MenuPlace | null): Point {
  return kept === null ? firstPlace(room) : docked({ x: kept.side === "left" ? 0 : room.width, y: kept.y }, room);
}

// The room the screen gives the menu now, its safe area measured with a hidden probe that menu.css sizes from the
// phone's safe area and the tokens.
function screenRoom(): Room {
  return measured((probe) => ({
    width: document.documentElement.clientWidth,
    height: window.innerHeight,
    safe: {
      top: px(probe.paddingTop),
      right: px(probe.paddingRight),
      bottom: px(probe.paddingBottom),
      left: px(probe.paddingLeft),
    },
  }));
}

/** The room `frame` gives the menu, as the specimen page shows it: all of it, with no safe area. */
export function roomIn(frame: HTMLElement): Room {
  return measured(() => ({
    width: frame.clientWidth,
    height: frame.clientHeight,
    safe: { top: 0, right: 0, bottom: 0, left: 0 },
  }));
}

// A room with its size and safe area from `sized`, and the margin, button and open menu's width from the tokens.
function measured(sized: (probe: CSSStyleDeclaration) => Pick<Room, "width" | "height" | "safe">): Room {
  const element = document.createElement("div");
  element.className = "menu-probe";
  document.body.append(element);
  const probe = getComputedStyle(element);
  const room = { ...sized(probe), margin: px(probe.marginLeft), button: px(probe.height), menuWidth: px(probe.width) };
  element.remove();
  return room;
}

function px(value: string): number {
  return Number.parseFloat(value) || 0;
}

// How far a press moves before it is a drag rather than a tap, in CSS pixels. Guessed.
const DRAG_FROM = 6;

/**
 * The one menu, `open` or not, starting at the place `kept`, if any, handing each place it docks at to `keep`; its button
 * is `tapped`, a tap outside is `left`. It shows `children` under `title`, with `back`, and keeps them while closing.
 */
export function Menu({
  open,
  recording,
  kept,
  keep,
  title,
  back,
  tapped,
  left,
  children,
}: {
  readonly open: boolean;
  readonly recording: boolean;
  readonly kept: MenuPlace | null;
  readonly keep: (place: MenuPlace) => void;
  readonly title: string;
  readonly back: (() => void) | null;
  readonly tapped: () => void;
  readonly left: () => void;
  readonly children: ReactNode;
}) {
  const [room, setRoom] = useState(screenRoom);
  const [at, setAt] = useState(() => keptIn(screenRoom(), kept));
  const [dragging, setDragging] = useState(false);
  const [closing, setClosing] = useState(false);
  const press = useRef<{ readonly start: Point; readonly from: Point; moved: boolean } | null>(null);
  const shown = useRef({ title, back, children });
  if (open) {
    shown.current = { title, back, children };
  }

  // Closing snaps back into the button, solid; opening and docking keep the spring.
  const wasOpen = useRef(open);
  useEffect(() => {
    if (wasOpen.current === open) {
      return;
    }
    wasOpen.current = open;
    if (open) {
      setClosing(false);
      return;
    }
    setClosing(true);
    const done = setTimeout(() => setClosing(false), tokenNumber(document.documentElement, "--motion-snap") * 1.5);
    return () => clearTimeout(done);
  }, [open]);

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
    return () => window.removeEventListener("resize", resized);
  }, []);

  useEffect(() => {
    if (!open) {
      return;
    }
    const away = (event: PointerEvent) => {
      if (!(event.target instanceof Element && event.target.closest(".menu-shape"))) {
        left();
      }
    };
    document.addEventListener("pointerdown", away);
    return () => document.removeEventListener("pointerdown", away);
  }, [open, left]);

  return (
    <MenuShape
      at={at}
      room={room}
      moment={open ? "open" : dragging ? "dragged" : closing ? "closing" : "resting"}
      recording={recording}
      title={shown.current.title}
      back={open ? back : null}
      press={{
        onPointerDown: (event) => {
          event.currentTarget.setPointerCapture(event.pointerId);
          press.current = { start: { x: event.clientX, y: event.clientY }, from: at, moved: false };
        },
        onPointerMove: (event) => {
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
        },
        onPointerUp: () => {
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
        },
        onPointerCancel: () => {
          if (press.current?.moved) {
            setDragging(false);
            setAt((was) => docked(was, room));
          }
          press.current = null;
        },
        // A keyboard's Enter or Space taps the button with no pointer; a pointer's tap was handled as it lifted.
        onClick: (event) => {
          if (event.detail === 0) {
            tapped();
          }
        },
      }}
    >
      {shown.current.children}
    </MenuShape>
  );
}

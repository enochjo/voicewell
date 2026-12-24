// A finger pulling out the Menu, which hangs past the screen's right edge, and pushing it back in. The numbers are the prototype's,
// as the owner tried it on their iPhone, where a pull never set off Safari's own swipe.
import { type RefObject, useLayoutEffect, useRef } from "react";

// How near the screen's right edge, in CSS pixels, a finger may press to pull it out, besides on its tab.
const NEAR_THE_EDGE = 44;
// How far, in CSS pixels, a finger moves before it counts as pulling, or as scrolling the page.
const PULLS_AFTER = 7;
// How fast, in CSS pixels a millisecond, a finger goes for its direction alone to decide where the Menu goes.
const FAST = 0.4;
// How far out, of 1, a slow finger must leave the Menu for it to go on out.
const FAR_ENOUGH = 0.4;
// How soon after a pull, in milliseconds, a tap is still that finger lifting.
const STILL_LIFTING = 60;

// The Menu's side of a pull.
interface Pulled {
  /** Whether a finger may pull it now. Once false, a pull under way lets it go, back in. */
  readonly able: boolean;
  /** Whether it rests out. */
  readonly out: boolean;
  /** Called as the finger holds it `share` of the way out, from 0 to 1. */
  readonly moved: (share: number) => void;
  /** Called as the finger lets go, for it to go on `out` or back in. */
  readonly letGo: (out: boolean) => void;
}

// A finger on the screen that may pull the Menu.
interface Press {
  readonly from: PointerEvent;
  readonly onTab: boolean;
  // How far out the Menu was as it was pressed, and has been pulled since: null until the finger pulls.
  readonly shareThen: number;
  pulledTo: number | null;
}

/** Lets a finger pull `menu` across by its own width: from its `tab`, from near the screen's edge, or, once it is out,
 * from anywhere. A tap still reaches what is tapped, but not the one that ends a pull. */
export function usePull(menu: RefObject<HTMLElement | null>, tab: RefObject<HTMLElement | null>, pulled: Pulled): void {
  const now = useRef(pulled);
  const pressing = useRef<Press | null>(null);
  useLayoutEffect(() => {
    now.current = pulled;
    const press = pressing.current;
    if (!pulled.able && press !== null) {
      pressing.current = null;
      if (press.pulledTo !== null) {
        pulled.letGo(false);
      }
    }
  });
  useLayoutEffect(() => {
    let liftedAt = Number.NEGATIVE_INFINITY;
    const pressed = (event: PointerEvent) => {
      const { able, out } = now.current;
      if (!event.isPrimary || !able || menu.current === null) {
        return;
      }
      const onTab = event.target instanceof Node && tab.current?.contains(event.target) === true;
      const edge = document.documentElement.clientWidth;
      if (onTab || out || edge - event.clientX < NEAR_THE_EDGE) {
        const shareThen = (edge - menu.current.getBoundingClientRect().left) / menu.current.offsetWidth;
        pressing.current = { from: event, onTab, shareThen, pulledTo: null };
      }
    };
    const moved = (event: PointerEvent) => {
      const press = pressing.current;
      if (press === null || !isSameFinger(event, press.from) || menu.current === null) {
        return;
      }
      const across = event.clientX - press.from.clientX;
      const down = event.clientY - press.from.clientY;
      if (press.pulledTo === null) {
        if (Math.abs(across) < PULLS_AFTER && Math.abs(down) < PULLS_AFTER) {
          return;
        }
        // It scrolls instead.
        if (Math.abs(down) > Math.abs(across) && !press.onTab) {
          pressing.current = null;
          return;
        }
      }
      press.pulledTo = Math.max(0, Math.min(1, press.shareThen - across / menu.current.offsetWidth));
      now.current.moved(press.pulledTo);
    };
    // Lifted, or taken over by Safari, as when it scrolls.
    const ended = (event: PointerEvent) => {
      const press = pressing.current;
      if (press === null || !isSameFinger(event, press.from)) {
        return;
      }
      const { from, pulledTo } = press;
      pressing.current = null;
      if (pulledTo !== null) {
        const across = event.clientX - from.clientX;
        const fast = event.type === "pointerup" && Math.abs(across) / (event.timeStamp - from.timeStamp) > FAST;
        liftedAt = event.timeStamp;
        now.current.letGo(fast ? across < 0 : pulledTo > FAR_ENOUGH);
      }
    };
    const clicked = (event: MouseEvent) => {
      if (event.timeStamp - liftedAt < STILL_LIFTING) {
        event.preventDefault();
        event.stopPropagation();
      }
    };
    const heard = new AbortController();
    const { signal } = heard;
    window.addEventListener("pointerdown", pressed, { signal });
    window.addEventListener("pointermove", moved, { signal });
    window.addEventListener("pointerup", ended, { signal });
    window.addEventListener("pointercancel", ended, { signal });
    window.addEventListener("click", clicked, { signal, capture: true });
    return () => heard.abort();
  }, [menu, tab]);
}

// Whether both events are of one finger, and neither a second one nor the pointer a browser moves by itself after a tap.
const isSameFinger = (one: PointerEvent, other: PointerEvent) =>
  one.pointerId === other.pointerId && one.pointerType === other.pointerType;

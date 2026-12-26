import type { RefObject } from "react";
import { hear } from "../world/world";
import type { Pulled, Pulling } from "./hooks/pull";
import { held } from "./share";

const NEAR_THE_EDGE = 44;
const PULLS_AFTER_PX = 7;
const FAST = 0.4;
const FAR_ENOUGH = 0.4;
const STILL_LIFTING = 60;

interface Press {
  readonly from: PointerEvent;
  readonly onTab: boolean;
  readonly shareThen: number;
  pulledTo: number | null;
}

export function pullsOn(
  menu: RefObject<HTMLElement | null>,
  tab: RefObject<HTMLElement | null>,
  pulled: () => Pulled,
): Pulling {
  let pressing: Press | null = null;
  let liftedAt = Number.NEGATIVE_INFINITY;
  const pressed = (event: PointerEvent) => {
    const { able, out } = pulled();
    if (!event.isPrimary || !able || menu.current === null) {
      return;
    }
    const onTab = event.target instanceof Node && tab.current?.contains(event.target) === true;
    const edge = document.documentElement.clientWidth;
    if (onTab || out || edge - event.clientX < NEAR_THE_EDGE) {
      const shareThen = (edge - menu.current.getBoundingClientRect().left) / menu.current.offsetWidth;
      pressing = { from: event, onTab, shareThen, pulledTo: null };
    }
  };
  const moved = (event: PointerEvent) => {
    if (pressing === null || !isSameFinger(event, pressing.from) || menu.current === null) {
      return;
    }
    const goes = pressing.pulledTo === null ? wayOf(event, pressing) : "across";
    if (goes === "down") {
      pressing = null;
    } else if (goes === "across") {
      const across = event.clientX - pressing.from.clientX;
      pressing.pulledTo = held(pressing.shareThen - across / menu.current.offsetWidth);
      pulled().moved(pressing.pulledTo, isFarEnough(pressing.pulledTo));
    }
  };
  const ended = (event: PointerEvent) => {
    if (pressing === null || !isSameFinger(event, pressing.from)) {
      return;
    }
    const { from, pulledTo } = pressing;
    pressing = null;
    if (pulledTo !== null) {
      const across = event.clientX - from.clientX;
      const fast = event.type === "pointerup" && Math.abs(across) / (event.timeStamp - from.timeStamp) > FAST;
      liftedAt = event.timeStamp;
      pulled().letGo(fast ? across < 0 : isFarEnough(pulledTo));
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
  hear("pointerdown", pressed, { signal });
  hear("pointermove", moved, { signal });
  hear("pointerup", ended, { signal });
  hear("pointercancel", ended, { signal });
  hear("click", clicked, { signal, capture: true });
  return {
    giveUp: () => {
      const wasPulled = pressing !== null && pressing.pulledTo !== null;
      pressing = null;
      if (wasPulled) {
        pulled().letGo(false);
      }
    },
    stop: () => heard.abort(),
  };
}

function wayOf(event: PointerEvent, { from, onTab }: Press): "across" | "down" | null {
  const across = Math.abs(event.clientX - from.clientX);
  const down = Math.abs(event.clientY - from.clientY);
  if (across < PULLS_AFTER_PX && down < PULLS_AFTER_PX) {
    return null;
  }
  return down > across && !onTab ? "down" : "across";
}

const isFarEnough = (share: number) => share > FAR_ENOUGH;

const isSameFinger = (one: PointerEvent, other: PointerEvent) =>
  one.pointerId === other.pointerId && one.pointerType === other.pointerType;

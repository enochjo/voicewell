// Every place a Phone page showed, second by second, worked out from what it was sent, for the Benchmark's Viewer.
import type { Ready } from "../world/front_desk_asks";
import type { ToPhone } from "../world/session_messages";
import { keeping, keptAfter } from "./kept";
import type { Place } from "./place";
import { type Happening, type PageStep, pageAfter, pageOpened, type WholePage } from "./whole_page";

// A Host's page opened again just before the session lets it in, so it has joined by then, as one with its mic on has.
function waiting(): WholePage {
  const key = "the-host-key";
  const { page } = pageOpened({ address: "http://voicewell", languages: [], kept: keptAfter(null, keeping({ key })) });
  const ready = {
    kind: "ready",
    session: { kind: "your_session", hosting: true, guest_key: "the-guest-key", group_name: "" },
    address: "http://session",
  } as const;
  const asked = { kind: "follow_start", key } as const;
  return pageAfter(page, { kind: "front_desk_answered", asked, text: JSON.stringify(ready satisfies Ready), at: 0 })
    .page;
}

/** @public
 * The place a Phone page showed at any second, from `received`: each message it was sent and its second, in order, from the
 * one that let it in.
 */
export function placesShown(
  received: readonly { readonly at: number; readonly message: ToPhone }[],
): (at: number) => Place {
  let page = waiting();
  const shown = [{ at: Number.NEGATIVE_INFINITY, place: page.place }];
  const later: { at: number; happening: Happening }[] = [];
  const take = (at: number, step: PageStep) => {
    page = step.page;
    for (const effect of step.effects) {
      if (effect.kind === "later") {
        later.push({ at: at + effect.seconds, happening: effect.happening });
      }
    }
    shown.push({ at, place: page.place });
  };
  const takeLaterUntil = (until: number) => {
    later.sort((one, other) => one.at - other.at);
    for (let due = later[0]; due !== undefined && due.at <= until; due = later[0]) {
      later.shift();
      take(due.at, pageAfter(page, due.happening));
    }
  };
  for (const { at, message } of received) {
    takeLaterUntil(at);
    take(at, pageAfter(page, { kind: "message_arrived", text: JSON.stringify(message) }));
  }
  takeLaterUntil(Number.POSITIVE_INFINITY);
  // The place shown at `at`: the last that began by then, found by halving.
  return (at) => {
    let low = 0;
    let high = shown.length - 1;
    while (low < high) {
      const middle = Math.ceil((low + high) / 2);
      if ((shown[middle]?.at ?? 0) <= at) {
        low = middle;
      } else {
        high = middle - 1;
      }
    }
    return (shown[low] as { readonly place: Place }).place;
  };
}

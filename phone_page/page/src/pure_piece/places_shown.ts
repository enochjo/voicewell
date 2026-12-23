// Every place a Phone page showed, second by second, worked out from what it was sent, for the Benchmark's Viewer.
import type { ToPhone } from "../world/phone_link";
import type { Place } from "./place";
import { type Happening, type PageStep, pageAfter, type WholePage } from "./whole_page";

// A page waiting to be let in, by the first message that does so. It only shows, so its address, marks and sign-in are never
// used.
const WAITING: WholePage = {
  place: {
    kind: "joining",
    sessionAddress: "http://session",
    speaks: null,
    mark: "nowhere",
    hosting: false,
    membership: null,
    inviting: null,
    invited: null,
    pace: null,
    lost: null,
  },
  signIn: { kind: "signed_out", googleClientId: "nowhere" },
};

// Lets in a page that was in before the first message kept. The Viewer shows no Group's name.
const LET_IN: ToPhone = { kind: "guests_phone", audio_path: "/audio", group_name: "" };

/** @public
 * The place a Phone page showed at any second, from `received`: each message it was sent and its second, in order. A page
 * `alreadyLetIn` is in the session from the start, as a Guest's.
 */
export function placesShown(
  received: readonly { readonly at: number; readonly message: ToPhone }[],
  alreadyLetIn: boolean,
): (at: number) => Place {
  const messages = alreadyLetIn ? [{ at: Number.NEGATIVE_INFINITY, message: LET_IN }, ...received] : received;
  let page = WAITING;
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
  for (const { at, message } of messages) {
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

import type { Ready } from "../wire/front_desk_asks";
import type { ToPhone } from "../wire/session_messages";
import { type ConversationShown, conversationShown } from "./conversation";
import type { Happening } from "./happening";
import { type PageHeld, pageIn } from "./held";
import { keeping, keptAfter } from "./kept";
import type { Place } from "./place";
import { type PageStep, pageAfter, pageOpened } from "./whole_page";

function waiting(): PageHeld {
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

export function conversationsShown(
  received: readonly { readonly at: number; readonly message: ToPhone }[],
): (at: number) => ConversationShown | null {
  let page = waiting();
  const shown: { readonly at: number; readonly place: Place }[] = [];
  const later: { at: number; happening: Happening }[] = [];
  const take = (at: number, step: PageStep) => {
    page = step.page;
    for (const effect of step.effects) {
      if (effect.kind === "later") {
        later.push({ at: at + effect.seconds, happening: effect.happening });
      }
    }
    shown.push({ at, place: pageIn(page).place });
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
  return (at) => {
    const place = shown.findLast((step) => step.at <= at)?.place;
    return place?.kind === "in_session" ? conversationShown(place.conversation) : null;
  };
}

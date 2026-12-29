import type { Effect } from "../core/effect";
import { ANSWERED_WITHIN_SECONDS, type AskEffect, isSentAsThePageCloses } from "../core/front_desk";
import type { Hears } from "../core/happening";
import { eachToDo, type PageStep } from "../core/held";
import { type KeepEffect, type Kept, keptAfter, NOTHING_KEPT, readKept } from "../core/kept";
import type { PageOpening } from "../core/whole_page";
import { asks, KEY_BYTES } from "../wire/front_desk_asks";
import { clock } from "./clock";
import { googleButtons } from "./google_button";
import { phoneConnections } from "./phone_connections";
import { unlessRefused } from "./refused";

export interface World {
  readonly opening: PageOpening;
  readonly carryOut: (step: PageStep) => void;
  readonly views: WorldOfViews;
}

export interface WorldOfViews {
  readonly address: URL;
  readonly newKey: () => string;
  readonly timeZone: () => string;
  readonly showGoogleButton: (parent: HTMLElement, clientId: string) => () => void;
}

const KEPT = "kept";

function kept(): Kept {
  try {
    return readKept(localStorage.getItem(KEPT));
  } catch (refused) {
    unlessRefused(refused);
    return NOTHING_KEPT;
  }
}

function keep(change: KeepEffect): void {
  try {
    localStorage.setItem(KEPT, JSON.stringify(keptAfter(kept(), change)));
  } catch (refused) {
    unlessRefused(refused);
  }
}

function copy(text: string, happened: Hears): void {
  navigator.clipboard.writeText(text).then(
    () => happened({ kind: "link_copied" }),
    (refused: unknown) => {
      unlessRefused(refused);
      happened({ kind: "link_not_copied" });
    },
  );
}

async function sharedWithPhone(link: string): Promise<void> {
  await navigator.share({ url: link });
}

function share(link: string, happened: Hears): void {
  sharedWithPhone(link).catch((failure: unknown) => {
    if (failure instanceof DOMException && failure.name === "AbortError") {
      return;
    }
    happened({ kind: "link_not_shared", link });
    if (!(failure instanceof TypeError)) {
      unlessRefused(failure);
    }
  });
}

export const scrolledTo = (): number => window.scrollY;

export const scrollDown = (by: number): void => window.scrollBy(0, by);

export function hear<Kind extends keyof WindowEventMap>(
  kind: Kind,
  then: (event: WindowEventMap[Kind]) => void,
  how: AddEventListenerOptions,
): void {
  window.addEventListener(kind, then, how);
}

function answerInTime(path: string, ask: Omit<RequestInit, "signal">): Promise<string> {
  const givingUp = new AbortController();
  const stopWaiting = clock.after(ANSWERED_WITHIN_SECONDS, () => givingUp.abort());
  return fetch(path, { ...ask, signal: givingUp.signal })
    .then((response) => response.text())
    .finally(stopWaiting);
}

function askFrontDesk({ asked }: AskEffect, happened: Hears): void {
  const answered = (text: string | null) => happened({ kind: "front_desk_answered", asked, text, at: clock.now() });
  answerInTime(asks[asked.kind].path, {
    method: "POST",
    body: JSON.stringify(asked),
    keepalive: isSentAsThePageCloses(asked),
  }).then(answered, (failure: unknown) => {
    if (!(failure instanceof TypeError)) {
      unlessRefused(failure);
    }
    answered(null);
  });
}

interface CheckoutTab {
  readonly open: () => void;
  readonly goTo: (address: string) => void;
  readonly close: () => void;
}

function checkoutTab(): CheckoutTab {
  let tab: Window | null = null;
  return {
    open: () => {
      tab = window.open("", "_blank");
    },
    goTo: (address) => {
      (tab ?? window).location.assign(address);
      tab = null;
    },
    close: () => {
      tab?.close();
      tab = null;
    },
  };
}

type SetForLater = Extract<Effect, { readonly kind: "later" }>;

function eachDueOnce(happened: Hears): (later: SetForLater) => void {
  const waiting = new Map<string, () => void>();
  return ({ seconds, happening }) => {
    const due = JSON.stringify(happening);
    waiting.get(due)?.();
    waiting.set(
      due,
      clock.after(seconds, () => happened(happening)),
    );
  };
}

function carryingOut(happened: Hears): (step: PageStep) => void {
  const connections = phoneConnections(happened);
  const checkout = checkoutTab();
  const fallsDue = eachDueOnce(happened);
  const carryOut = (effect: Effect): void => {
    switch (effect.kind) {
      case "ask_front_desk":
        askFrontDesk(effect, happened);
        return;
      case "later":
        fallsDue(effect);
        return;
      case "keep":
      case "forget_key":
        keep(effect);
        return;
      case "leave_invite":
        window.history.replaceState(null, "", window.location.pathname);
        return;
      case "begin_checkout":
        checkout.open();
        return;
      case "open_checkout":
        checkout.goTo(effect.address);
        return;
      case "close_checkout":
        checkout.close();
        return;
      case "connect":
        connections.connect(effect);
        return;
      case "record":
        connections.record(effect);
        return;
      case "tell_session":
        connections.send(effect.connection, JSON.stringify(effect.message));
        return;
      case "send_audio":
        connections.send(effect.connection, effect.frame);
        return;
      case "let_go":
        connections.letGo(effect.connection);
        return;
      case "copy":
        copy(effect.text, happened);
        return;
      case "share":
        share(effect.link, happened);
        return;
    }
  };
  return (step) => eachToDo(step, carryOut);
}

export function worldOf(happened: Hears): World {
  const address = new URL(window.location.href);
  return {
    opening: { address, languages: navigator.languages, kept: kept() },
    carryOut: carryingOut(happened),
    views: {
      address,
      newKey: () => btoa(String.fromCharCode(...crypto.getRandomValues(new Uint8Array(KEY_BYTES)))),
      timeZone: () => Intl.DateTimeFormat().resolvedOptions().timeZone,
      showGoogleButton: googleButtons(happened),
    },
  };
}

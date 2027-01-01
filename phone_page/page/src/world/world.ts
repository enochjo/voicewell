import { ANSWERED_WITHIN_SECONDS, type AskEffect } from "../core/front_desk";
import type { Happened } from "../core/happening";
import { type KeepEffect, keptAfter } from "../core/kept";
import type { Effect } from "../core/step";
import type { PageOpening } from "../core/whole_page";
import { asks, KEY_BYTES } from "../wire/front_desk_asks";
import type { HostKey } from "../wire/keys";
import { named } from "../wire/read";
import { clock } from "./clock";
import { googleButtonShown } from "./google_button";
import { phoneConnections } from "./phone_connections";

export interface World {
  readonly opening: PageOpening;
  readonly carryOut: (effect: Effect) => void;
  readonly newKey: () => HostKey;
  readonly timeZone: () => string;
  readonly showGoogleButton: (parent: HTMLElement, clientId: string) => () => void;
}

const KEPT = "kept";

function kept(): string | null {
  try {
    return localStorage.getItem(KEPT);
  } catch {
    return null;
  }
}

function keep(change: KeepEffect): void {
  try {
    localStorage.setItem(KEPT, keptAfter(kept(), change));
  } catch (refused) {
    console.warn("This phone keeps nothing for Voicewell", refused);
  }
}

function copy(text: string, happened: Happened): void {
  navigator.clipboard.writeText(text).then(
    () => happened({ kind: "link_copied" }),
    () => happened({ kind: "link_not_copied" }),
  );
}

async function sharedWithPhone(link: string): Promise<void> {
  await navigator.share({ url: link });
}

function share(link: string, happened: Happened): void {
  sharedWithPhone(link).catch(({ name }: Error) => {
    if (name !== "AbortError") {
      happened({ kind: "link_not_shared", link });
    }
  });
}

export const scrolledTo = (): number => window.scrollY;

export const scrollTo = (top: number, behavior: "instant" | "smooth"): void => window.scrollTo({ top, behavior });

export function hear<Kind extends keyof WindowEventMap>(
  kind: Kind,
  then: (event: WindowEventMap[Kind]) => void,
  how: AddEventListenerOptions,
): void {
  window.addEventListener(kind, then, how);
}

function askFrontDesk({ asked, after: wait }: AskEffect, happened: Happened): void {
  const made = () => {
    const askedAt = clock.now();
    const answered = (text: string | null) =>
      happened({ kind: "front_desk_answered", asked, text, askedAt, at: clock.now() });
    const givingUp = new AbortController();
    const stopWaiting = clock.after(ANSWERED_WITHIN_SECONDS, () => givingUp.abort());
    fetch(asks[asked.kind].path, {
      method: "POST",
      body: JSON.stringify(asked),
      signal: givingUp.signal,
      keepalive: asked.kind === "end_or_cancel",
    })
      .then((response) => response.text())
      .finally(stopWaiting)
      .then(answered, () => answered(null));
  };
  if (wait === 0) {
    made();
  } else {
    clock.after(wait, made);
  }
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
    goTo: (address) => (tab ?? window).location.assign(address),
    close: () => {
      tab?.close();
      tab = null;
    },
  };
}

function carryingOut(happened: Happened): (effect: Effect) => void {
  const connections = phoneConnections(happened);
  const checkout = checkoutTab();
  return (effect) => {
    switch (effect.kind) {
      case "ask_front_desk":
        if (effect.asked.kind === "buy") {
          checkout.open();
        }
        askFrontDesk(effect, happened);
        return;
      case "later":
        clock.after(effect.seconds, () => happened(effect.happening));
        return;
      case "keep":
      case "forget_key":
        keep(effect);
        return;
      case "leave_link":
        window.history.replaceState(null, "", window.location.pathname);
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
}

export function worldOf(happened: Happened): World {
  return {
    opening: {
      address: window.location.href,
      languages: navigator.languages,
      kept: kept(),
    },
    carryOut: carryingOut(happened),
    newKey: () => named<HostKey>(btoa(String.fromCharCode(...crypto.getRandomValues(new Uint8Array(KEY_BYTES))))),
    timeZone: () => Intl.DateTimeFormat().resolvedOptions().timeZone,
    showGoogleButton: (parent, clientId) =>
      googleButtonShown(parent, clientId, {
        signedIn: (idToken) => happened({ kind: "google_signed_in", idToken }),
        failed: () => happened({ kind: "google_button_failed" }),
      }),
  };
}

import { ANSWERED_WITHIN_SECONDS, type AskEffect } from "../core/front_desk";
import type { Happened } from "../core/happening";
import { type KeepEffect, keptAfter } from "../core/kept";
import type { Effect } from "../core/step";
import type { PageOpening } from "../core/whole_page";
import { asks, KEY_BYTES } from "../wire/front_desk_asks";
import { clock } from "./clock";
import { googleButtonShown } from "./google_button";
import { phoneConnections } from "./phone_connections";

export interface World {
  readonly opening: PageOpening;
  readonly carryOut: (effect: Effect) => void;
  readonly newKey: () => string;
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

async function share(link: string): Promise<void> {
  await navigator.share({ url: link });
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

export function worldOf(happened: Happened): World {
  const connections = phoneConnections(happened);
  let checkoutTab: Window | null = null;

  const { now, after } = clock;

  function askFrontDesk({ asked, after: wait }: AskEffect): void {
    const answered = (text: string | null) => happened({ kind: "front_desk_answered", asked, text, at: now() });
    const made = () => {
      const givingUp = new AbortController();
      const stopWaiting = after(ANSWERED_WITHIN_SECONDS, () => givingUp.abort());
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
      after(wait, made);
    }
  }

  function carryOut(effect: Effect): void {
    switch (effect.kind) {
      case "ask_front_desk":
        if (effect.asked.kind === "buy") {
          checkoutTab = window.open("", "_blank");
        }
        askFrontDesk(effect);
        return;
      case "later":
        after(effect.seconds, () => happened(effect.happening));
        return;
      case "keep":
      case "forget_key":
        keep(effect);
        return;
      case "leave_invite":
        window.history.replaceState(null, "", window.location.pathname);
        return;
      case "open_checkout":
        if (checkoutTab === null) {
          window.location.assign(effect.address);
        } else {
          checkoutTab.location.assign(effect.address);
        }
        return;
      case "close_checkout":
        checkoutTab?.close();
        checkoutTab = null;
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
        navigator.clipboard.writeText(effect.text).then(
          () => happened({ kind: "link_copied" }),
          () => happened({ kind: "link_not_copied" }),
        );
        return;
      case "share":
        share(effect.link).catch(({ name }: Error) => {
          if (name !== "AbortError") {
            happened({ kind: "link_not_shared", link: effect.link });
          }
        });
        return;
    }
  }

  return {
    opening: {
      address: window.location.href,
      languages: navigator.languages,
      kept: kept(),
    },
    carryOut,
    newKey: () => btoa(String.fromCharCode(...crypto.getRandomValues(new Uint8Array(KEY_BYTES)))),
    timeZone: () => Intl.DateTimeFormat().resolvedOptions().timeZone,
    showGoogleButton: (parent, clientId) =>
      googleButtonShown(
        parent,
        clientId,
        (idToken) => happened({ kind: "google_signed_in", idToken }),
        () => happened({ kind: "google_button_failed" }),
      ),
  };
}

// The World: everything outside the Phone page that it acts on and hears from. The Front desk, the session's Phone
// connections, the mic, the clipboard, Stripe's Checkout tab, Google sign-in and the browser's own storage.

import { ANSWERED_WITHIN, type AskEffect } from "../core/front_desk";
import { type KeepEffect, keptAfter } from "../core/kept";
import type { Effect } from "../core/step";
import type { Happened, PageOpening } from "../core/whole_page";
import { clock } from "./clock";
import { asks, keyBytes } from "./front_desk_asks";
import { googleButtonShown } from "./google_button";
import { phoneConnections } from "./phone_connections";

/** The outside world, as the Phone page meets it. */
export interface World {
  readonly opening: PageOpening;
  /** What comes back is told as a happening, never before this returns. */
  carryOut(effect: Effect): void;
  /** A Host key for one start, which no other has and nobody can guess. */
  newKey(): string;
  /** Shows Google's own sign-in button for the client `clientId` in `parent`, until the function it gives is called. */
  showGoogleButton(parent: HTMLElement, clientId: string): () => void;
}

// What the browser's own storage calls all it keeps for the page.
const KEPT = "kept";

// What the browser keeps for the page, null for nothing, as when it refuses the page its storage.
function kept(): string | null {
  try {
    return localStorage.getItem(KEPT);
  } catch {
    return null;
  }
}

// Has the browser keep the change. One that refuses, or has no room, goes on as it was, and the page as if it had kept it:
// only a page opened again knows less.
function keep(change: KeepEffect): void {
  try {
    localStorage.setItem(KEPT, keptAfter(kept(), change));
  } catch {}
}

/** The World of a page told what happens by `happened`. */
export function worldOf(happened: Happened): World {
  const connections = phoneConnections(happened);
  // The tab opened for Stripe's Checkout page as Buy was last tapped, or null when the browser opened none.
  let checkoutTab: Window | null = null;

  const { now, after } = clock;

  // Asks the Front desk what `effect` says, telling its answer, or that none came in the time it has.
  function askFrontDesk({ asked, after: wait }: AskEffect): void {
    const answered = (text: string | null) => happened({ kind: "front_desk_answered", asked, text, at: now() });
    const made = () => {
      const givingUp = new AbortController();
      const stopWaiting = after(ANSWERED_WITHIN, () => givingUp.abort());
      // An end is sent though the page closes at once, as billing goes on until it is heard.
      void fetch(asks[asked.kind].path, {
        method: "POST",
        body: JSON.stringify(asked),
        signal: givingUp.signal,
        keepalive: asked.kind === "end_or_cancel",
      })
        .then((response) => response.text())
        .finally(stopWaiting)
        .then(answered, () => answered(null));
    };
    // Not even a moment later, as the page may close straight after the tap.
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
          // Opened as the person taps, so the browser lets it open; the page, and any session, stays in this tab.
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
        void navigator.clipboard.writeText(effect.text).then(
          () => happened({ kind: "link_copied" }),
          () => undefined,
        );
        return;
      // Closing the sheet unshared is no failure.
      case "share":
        void navigator.share?.({ url: effect.link }).catch(() => undefined);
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
    newKey: () => btoa(String.fromCharCode(...crypto.getRandomValues(new Uint8Array(keyBytes)))),
    showGoogleButton: (parent, clientId) =>
      googleButtonShown(parent, clientId, (idToken) => happened({ kind: "google_signed_in", idToken })),
  };
}

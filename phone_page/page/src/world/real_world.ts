// The Real World: the Front desk, the session's Phone connections, the mic, the clipboard, Stripe's Checkout tab,
// Google sign-in, the browser's own storage and its clock, as the shipped Phone page meets them.

import { ASKS, type AskEffect } from "../pure_piece/front_desk";
import type { Effect } from "../pure_piece/step";
import { realClock } from "./clock";
import { googleButtonShown } from "./google_button";
import { phoneConnections } from "./phone_connections";
import { newMark } from "./phone_link";
import type { MakeWorld, World } from "./world";

// Where in the browser's own storage the page keeps its sign-in mark, and the mark that gets it back into its session.
const signInKey = "sign_in";
const markKey = "mark";
// Where it keeps the Group and My language of the last start, for Start to offer next time.
const startKey = "start";

/** The World the shipped Phone page lives in. */
export const realWorld: MakeWorld = (happened): World => {
  const connections = phoneConnections(happened);
  // The tab opened for Stripe's Checkout page as Buy was last tapped, or null when the browser opened none.
  let checkoutTab: Window | null = null;

  const { now, after } = realClock;

  // Asks the Front desk what `effect` says, telling its answer, or that none came in the time it has.
  function askFrontDesk({ ask, headers, after: wait }: AskEffect): void {
    const { path, method, within } = ASKS[ask];
    const answered = (text: string | null) => happened({ kind: "front_desk_answered", ask, headers, text, at: now() });
    const made = () => {
      const givingUp = new AbortController();
      const stopWaiting = after(within, () => givingUp.abort());
      // An end is sent though the page closes at once, as billing goes on until it is heard.
      void fetch(path, { method, headers, signal: givingUp.signal, keepalive: ask === "end_start" })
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
        if (effect.ask === "buy") {
          // Opened as the person taps, so the browser lets it open; the page, and any session, stays in this tab.
          checkoutTab = window.open("", "_blank");
        }
        askFrontDesk(effect);
        return;
      case "later":
        after(effect.seconds, () => happened(effect.happening));
        return;
      case "keep_sign_in":
        if (effect.mark === null) {
          localStorage.removeItem(signInKey);
        } else {
          localStorage.setItem(signInKey, effect.mark);
        }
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
      case "keep_start":
        localStorage.setItem(startKey, effect.kept);
        return;
      case "keep_mark":
        localStorage.setItem(markKey, effect.mark);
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
      // Only a secure page may copy, so over the Mac's plain address nothing is copied; nor is a refused copy.
      case "copy":
        void navigator.clipboard?.writeText(effect.text).then(
          () => happened({ kind: "link_copied" }),
          () => undefined,
        );
        return;
      // Only a secure page may share, so over the Mac's plain address no sheet opens; closing it unshared is no failure.
      case "share":
        void navigator.share?.({ url: effect.link }).catch(() => undefined);
        return;
    }
  }

  return {
    opening: {
      address: window.location.href,
      languages: navigator.languages,
      keptMark: localStorage.getItem(markKey),
      keptStart: localStorage.getItem(startKey),
      keptSignIn: localStorage.getItem(signInKey),
    },
    carryOut,
    // Every answer comes later, so the page is drawn at once.
    opened: (draw) => draw(),
    newMark,
    clock: realClock,
    showGoogleButton: (parent, clientId) =>
      googleButtonShown(parent, clientId, (idToken) => happened({ kind: "google_signed_in", idToken })),
  };
};

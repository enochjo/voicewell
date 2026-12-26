import { targetLanguageDeviceTags, targetLanguages } from "../wire/session_messages";
import type { LanguageHappening } from "./happening";
import { type PageHeld, pageIn } from "./held";
import { hasJoined, type Invited } from "./place";
import type { Effect, Handlers } from "./step";

export const languageHandlers: Handlers<LanguageHappening> = {
  speaks_chosen: (place, { language }) => {
    switch (place.kind) {
      case "start":
        return { place: { ...place, speaks: language, open: null }, effects: [] };
      case "starting_up":
      case "joining":
        return { place: { ...place, speaks: language, invited: chosenOn(place) }, effects: [] };
      case "in_session":
        return {
          place: { ...place, speaks: language, invited: chosenOn(place), menu: { ...place.menu, row: null } },
          effects: hasJoined(place) ? [speaking(language)] : [],
        };
      case "session_ended":
        throw new Error(`The page got a choice of language while showing ${place.kind}`);
    }
  },
};

const chosenOn = ({ invited }: { readonly invited: Invited | null }) => (invited === null ? null : { choosing: false });

export function speaking(language: string): Effect {
  return { kind: "tell_session", connection: "text", message: { kind: "language_chosen", language } };
}

export function readableOf(deviceLanguages: readonly string[]): string | null {
  for (const tag of deviceLanguages) {
    const language = tag.split("-")[0]?.toLowerCase();
    const found = Object.entries(targetLanguageDeviceTags).find(([, deviceTag]) => deviceTag === language);
    if (found !== undefined) {
      return found[0];
    }
  }
  return null;
}

export function chosen(speaks: string | null): string {
  if (speaks === null) {
    throw new Error("The person went on with no language chosen");
  }
  return speaks;
}

export function spokenOn(speaks: string | null): string {
  return speaks === null ? "a language you choose" : nameOf(speaks);
}

export const CHOOSE_FIRST = "Choose a language first.";

export function languageShown(page: PageHeld): string | null {
  return pageIn(page).place.speaks;
}

interface LanguageShown {
  readonly code: string;
  readonly name: string;
  readonly chosen: boolean;
}

export function languagesShown(page: PageHeld): readonly LanguageShown[] {
  const speaks = languageShown(page);
  return Object.entries(targetLanguages).map(([code, name]) => ({ code, name, chosen: code === speaks }));
}

export function nameOf(code: string): string {
  const names: Readonly<Record<string, string>> = targetLanguages;
  return names[code] ?? "another language";
}

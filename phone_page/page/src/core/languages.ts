import { type LanguageCode, targetLanguageDeviceTags, targetLanguages } from "../wire/session_messages";
import type { LanguageHappening } from "./happening";
import { type PageHeld, pageIn } from "./held";
import { hasJoined, type Invited } from "./place";
import { READABLE } from "./readable";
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

export function speaking(language: LanguageCode): Effect {
  return { kind: "tell_session", connection: "text", message: { kind: "language_chosen", language } };
}

export function readableOf(deviceLanguages: readonly string[]): LanguageCode | null {
  for (const tag of deviceLanguages) {
    const language = tag.split("-")[0]?.toLowerCase();
    const found = READABLE.find((code) => targetLanguageDeviceTags[code] === language);
    if (found !== undefined) {
      return found;
    }
  }
  return null;
}

export function chosen(speaks: LanguageCode | null): LanguageCode {
  if (speaks === null) {
    throw new Error("The person went on with no language chosen");
  }
  return speaks;
}

export function spokenOn(speaks: LanguageCode | null): string {
  return speaks === null ? "a language you choose" : nameOf(speaks);
}

export const CHOOSE_FIRST = "Choose a language first.";

export function languageShown(page: PageHeld): LanguageCode | null {
  return pageIn(page).place.speaks;
}

interface LanguageShown {
  readonly code: LanguageCode;
  readonly name: string;
  readonly chosen: boolean;
}

export function languagesShown(page: PageHeld): readonly LanguageShown[] {
  const speaks = languageShown(page);
  return READABLE.map((code) => ({ code, name: nameOf(code), chosen: code === speaks }));
}

export function nameOf(code: LanguageCode): string {
  return targetLanguages[code];
}

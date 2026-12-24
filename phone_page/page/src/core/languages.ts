// The language a Phone's reader speaks: the first it starts in, one chosen since, and each by name.
import { targetLanguageDeviceTags, targetLanguages } from "../world/session_messages";
import type { Invited } from "./joining";
import { hasJoined } from "./place";
import type { Effect, Handlers } from "./step";

/** Something that happened to My language. */
export type LanguageHappening =
  // The person chose `language`, one of the Target languages by its code.
  { readonly kind: "speaks_chosen"; readonly language: string };

/** What the page does on each. */
export const languageHandlers: Handlers<LanguageHappening> = {
  // It shuts what the language was chosen in.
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

// You're invited, its languages shut.
const chosenOn = ({ invited }: { readonly invited: Invited | null }) => (invited === null ? null : { choosing: false });

/** Telling the session the page's reader speaks `language`. */
export function speaking(language: string): Effect {
  return { kind: "tell_session", connection: "text", message: { kind: "language_chosen", language } };
}

/** The first of `deviceLanguages`, tags such as "ko-KR", that a Phone can read in, by its code; or null. */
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

/** The language `speaks`, which its person chose before the tap that asks for it. */
export function chosen(speaks: string | null): string {
  if (speaks === null) {
    throw new Error("The person went on with no language chosen");
  }
  return speaks;
}

/** The language `speaks` as a sentence names it, though none is chosen yet. */
export function spokenOn(speaks: string | null): string {
  return speaks === null ? "a language you choose" : nameOf(speaks);
}

/** What is in the way while no language is chosen. */
export const chooseFirst = "Choose a language first.";

/** The name of the language `code`, in its own script; "another language" for one newer than this page. */
export function nameOf(code: string): string {
  return targetLanguages[code as keyof typeof targetLanguages] ?? "another language";
}

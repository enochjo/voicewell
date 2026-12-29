import { type Language, targetLanguages } from "../wire/session_messages";
import type { LanguageHappening } from "./happening";
import { type PageHeld, pageIn } from "./held";
import { type Invited, invitedLanguageChosen } from "./invited";
import { changes } from "./machine";
import { hasJoined, speaking } from "./place";
import { languageIn, nameOf } from "./readable";
import { type Handlers, onlyHappensAt } from "./step";

export const languageHandlers: Handlers<LanguageHappening> = {
  speaks_chosen: onlyHappensAt({
    start: (place, { language }) => changes(place, { speaks: language, open: null }, []),
    starting_up: (place, { language }) => changes(place, { speaks: language, invited: chosenOn(place) }, []),
    joining: (place, { language }) => changes(place, { speaks: language, invited: chosenOn(place) }, []),
    in_session: (place, { language }) =>
      changes(
        place,
        { speaks: language, invited: chosenOn(place), menu: { ...place.menu, row: null } },
        hasJoined(place) ? [speaking(language)] : [],
      ),
  }),
};

const chosenOn = ({ invited }: { readonly invited: Invited | null }) =>
  invited === null ? null : invitedLanguageChosen(invited);

export function chosen(speaks: Language | null): Language {
  if (speaks === null) {
    throw new Error("The person went on with no language chosen");
  }
  return speaks;
}

export function spokenOn(speaks: Language | null): string {
  return speaks === null ? "a language you choose" : nameOf(speaks);
}

export const CHOOSE_FIRST = "Choose a language first.";

export function languageShown(page: PageHeld): Language | null {
  return pageIn(page).place.speaks;
}

interface LanguageShown {
  readonly language: Language;
  readonly name: string;
  readonly chosen: boolean;
}

export function languagesShown(page: PageHeld): readonly LanguageShown[] {
  const speaks = languageShown(page);
  return Object.entries(targetLanguages).flatMap(([code, name]) => {
    const language = languageIn(code);
    return language === null ? [] : [{ language, name, chosen: language === speaks }];
  });
}

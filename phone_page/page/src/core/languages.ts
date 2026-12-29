import { type Language, targetLanguages } from "../wire/session_messages";
import type { LanguageHappening } from "./happening";
import { type PageHeld, pageIn } from "./held";
import { invitedLanguageChosen } from "./invited";
import { changes } from "./machine";
import { hasJoined, speaking } from "./place";
import { languageIn, nameOf } from "./readable";
import { rowShut } from "./row_open";
import { type Handlers, onlyHappensAt } from "./step";

export const languageHandlers: Handlers<LanguageHappening> = {
  speaks_chosen: onlyHappensAt({
    start: (place, { language }) => changes(place, { speaks: language, open: rowShut(place.open) }, []),
    starting_up: (place, { language }) =>
      changes(place, { speaks: language, invited: invitedLanguageChosen(place.invited) }, []),
    joining: (place, { language }) =>
      changes(place, { speaks: language, invited: invitedLanguageChosen(place.invited) }, []),
    in_session: (place, { language }) =>
      changes(
        place,
        { speaks: language, invited: invitedLanguageChosen(place.invited), row: rowShut(place.row) },
        hasJoined(place) ? [speaking(language)] : [],
      ),
  }),
};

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

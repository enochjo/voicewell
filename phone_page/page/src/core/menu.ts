import { namingShown, namingShut } from "./conversation";
import type { MenuHappening, Reported } from "./happening";
import { type PageHeld, pageIn } from "./held";
import { micWanted, whereSoundGoes } from "./mic";
import { type MenuPart, type MenuRow, type Place, type PlaceOf, rowTapped, sessionOn } from "./place";
import { nameOf } from "./readable";
import { type Handlers, mayComeLate, onlyHappensAt } from "./step";

export const menuShut: MenuPart = { out: false, row: null };

export const menuHandlers: Handlers<MenuHappening> = {
  menu_pulled: mayComeLate({
    in_session: (place, { out }) => ({ to: { ...place, menu: { ...place.menu, out } }, effects: [] }),
  }),
  veil_tapped: onlyHappensAt({
    in_session: (place) => ({
      to: namingShown(place) === null ? { ...place, menu: { ...place.menu, out: false } } : namingShut(place),
      effects: [],
    }),
  }),
  menu_row_tapped: onlyHappensAt({
    in_session: (place, { row }) => ({ to: { ...place, menu: rowTapped(place.menu, row) }, effects: [] }),
  }),
  buy_credits_tapped: onlyHappensAt({
    in_session: (place) => ({ to: { ...place, menu: { out: true, row: "credits" } }, effects: [] }),
  }),
};

export interface MenuRowShown {
  readonly name: MenuRow;
  readonly tapped: Reported;
}

type MicShown = { readonly kind: "asks"; readonly asks: string } | { readonly kind: "switch"; readonly on: boolean };

export interface MenuShown {
  readonly out: boolean;
  readonly group: string;
  readonly status: string;
  readonly speaks: string;
  readonly mic: MicShown;
  readonly rows: readonly MenuRowShown[];
  readonly open: MenuRow | null;
}

export const micOnShown = ({ mic }: MenuShown): boolean => mic.kind === "switch" && mic.on;

export function menuShown(page: PageHeld): MenuShown | null {
  return menuOf(pageIn(page).place);
}

export function menuOf(place: Place): MenuShown | null {
  const inSession = sessionOn(place);
  if (inSession === null) {
    return null;
  }
  switch (inSession.recorder.kind) {
    case "waiting":
      return null;
    case "reading":
      return menuWith(inSession, { kind: "asks", asks: whereSoundGoes(inSession.session.hosting) });
    case "ready":
    case "record_starting":
    case "off_but_wanted":
    case "recording":
      return menuWith(inSession, { kind: "switch", on: micWanted(inSession.recorder) });
  }
}

function menuWith(place: PlaceOf<"in_session">, mic: MicShown): MenuShown {
  const { here } = place;
  return {
    out: place.menu.out,
    group: place.session.group_name,
    status: here === 0 ? "Translating" : `Translating · ${here} here`,
    speaks: place.speaks === null ? "Choose one" : nameOf(place.speaks),
    mic,
    rows: place.session.hosting
      ? [opening("language"), micRow, opening("invite"), opening("credits"), opening("end")]
      : [opening("language"), micRow, opening("invite"), opening("member")],
    open: place.menu.row,
  };
}

const micRow: MenuRowShown = { name: "mic", tapped: { kind: "mic_tapped" } };

function opening(row: Exclude<MenuRow, "mic">): MenuRowShown {
  return { name: row, tapped: { kind: "menu_row_tapped", row } };
}

export function menuIsOut(place: Place): boolean {
  return menuOf(place)?.out === true;
}

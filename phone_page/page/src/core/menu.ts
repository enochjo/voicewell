import { namingShown, namingShut } from "./conversation";
import type { MenuHappening, MenuRow, Reported } from "./happening";
import { type PageHeld, pageIn } from "./held";
import { changes } from "./machine";
import { whereSoundGoes } from "./mic";
import { type MenuPart, type Place, type PlaceOf, sessionOn } from "./place";
import { nameOf } from "./readable";
import { micWanted } from "./recorder";
import { type Handlers, onlyHappensAt } from "./step";

const menuNow = (place: PlaceOf<"in_session">, menu: Partial<MenuPart>) =>
  changes(place, { menu: { ...place.menu, ...menu } }, []);

export const menuHandlers: Handlers<MenuHappening> = {
  menu_pulled: onlyHappensAt({ in_session: (place, { out }) => menuNow(place, { out }) }),
  menu_tab_tapped: onlyHappensAt({ in_session: (place) => menuNow(place, { out: !place.menu.out }) }),
  veil_tapped: onlyHappensAt({
    in_session: (place) => (namingShown(place) === null ? menuNow(place, { out: false }) : namingShut(place, [])),
  }),
  menu_row_tapped: onlyHappensAt({
    in_session: (place, { row }) => menuNow(place, { row: place.menu.row === row ? null : row }),
  }),
  menu_button_tapped: onlyHappensAt({
    in_session: (place, { opens }) => menuNow(place, { out: true, row: opens }),
  }),
};

export interface MenuRowShown {
  readonly name: MenuRow;
  readonly danger: boolean;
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
  const micRow = mic.kind === "asks" ? opening("mic") : micSwitch;
  return {
    out: place.menu.out,
    group: place.session.group_name,
    status: here === 0 ? "Translating" : `Translating · ${here} here`,
    speaks: place.speaks === null ? "Choose one" : nameOf(place.speaks),
    mic,
    rows: place.session.hosting
      ? [opening("language"), micRow, opening("invite"), opening("credits"), endRow]
      : [opening("language"), micRow, opening("invite"), opening("member")],
    open: place.menu.row,
  };
}

const micSwitch: MenuRowShown = { name: "mic", danger: false, tapped: { kind: "mic_tapped" } };

const endRow: MenuRowShown = { name: "end", danger: true, tapped: { kind: "menu_row_tapped", row: "end" } };

function opening(row: MenuRow): MenuRowShown {
  return { name: row, danger: false, tapped: { kind: "menu_row_tapped", row } };
}

export function menuIsOut(place: Place): boolean {
  return menuOf(place)?.out === true;
}

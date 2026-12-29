import type { MadeName } from "../wire/front_desk_asks";
import { namingShown } from "./conversation";
import { counted } from "./counted";
import type { MenuHappening, MenuRow, Reported } from "./happening";
import { type PageHeld, pageIn } from "./held";
import { changes } from "./machine";
import { isOut, menuPulledOut, menuPutIn } from "./menu_out";
import { whereSoundGoes } from "./mic";
import { namingShut } from "./naming";
import { type Place, type PlaceOf, sessionOn } from "./place";
import { nameOf } from "./readable";
import { micWanted } from "./recorder";
import { openIn, rowOpened, rowTapped } from "./row_open";
import { type Handlers, onlyHappensAt } from "./step";

export const menuHandlers: Handlers<MenuHappening> = {
  menu_pulled: onlyHappensAt({
    in_session: (place, { out }) =>
      changes(place, { menu: out ? menuPulledOut(place.menu) : menuPutIn(place.menu) }, []),
  }),
  menu_tab_tapped: onlyHappensAt({
    in_session: (place) =>
      changes(place, { menu: isOut(place.menu) ? menuPutIn(place.menu) : menuPulledOut(place.menu) }, []),
  }),
  veil_tapped: onlyHappensAt({
    in_session: (place) =>
      namingShown(place) === null
        ? changes(place, { menu: menuPutIn(place.menu) }, [])
        : changes(place, { naming: namingShut(place.naming) }, []),
  }),
  menu_row_tapped: onlyHappensAt({
    in_session: (place, { row }) => changes(place, { row: rowTapped(place.row, row) }, []),
  }),
  menu_button_tapped: onlyHappensAt({
    in_session: (place, { opens }) =>
      changes(place, { menu: menuPulledOut(place.menu), row: rowOpened(place.row, opens) }, []),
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
  readonly group: MadeName;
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
      return menuWith(inSession, { kind: "asks", asks: whereSoundGoes(inSession.ready.session.hosting) });
    case "ready":
    case "record_starting":
    case "not_allowed":
    case "off_but_wanted":
    case "recording":
      return menuWith(inSession, { kind: "switch", on: micWanted(inSession.recorder) });
  }
}

function menuWith(place: PlaceOf<"in_session">, mic: MicShown): MenuShown {
  const {
    ready: { session },
    here,
  } = place;
  const micRow = mic.kind === "asks" ? opening("mic") : micSwitch;
  return {
    out: isOut(place.menu),
    group: session.group_name,
    status:
      here === null || here.count === 0
        ? "Translating"
        : `Translating · ${counted(here.count, { one: "here", many: "here" })}`,
    speaks: place.speaks === null ? "Choose one" : nameOf(place.speaks),
    mic,
    rows: session.hosting
      ? [opening("language"), micRow, opening("invite"), opening("credits"), endRow]
      : [opening("language"), micRow, opening("invite"), opening("member")],
    open: openIn(place.row),
  };
}

const micSwitch: MenuRowShown = { name: "mic", danger: false, tapped: { kind: "mic_tapped" } };

const endRow: MenuRowShown = { name: "end", danger: true, tapped: { kind: "menu_row_tapped", row: "end" } };

function opening(row: Exclude<MenuRow, "end">): MenuRowShown {
  return { name: row, danger: false, tapped: { kind: "menu_row_tapped", row } };
}

export function menuIsOut(place: Place): boolean {
  return menuOf(place)?.out === true;
}

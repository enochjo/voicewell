import { namingShown, namingShut } from "./conversation";
import type { Happening, MenuHappening } from "./happening";
import { nameOf } from "./languages";
import { micWanted, whereSoundGoes } from "./mic";
import { type MenuPart, type MenuRow, type Place, type PlaceOf, rowTapped } from "./place";
import { type Handlers, type Step, unchanged } from "./step";

export const menuShut: MenuPart = { out: false, row: null };

export const menuHandlers: Handlers<MenuHappening> = {
  menu_pulled: (place, { out }) => pulled(place, out),
  veil_tapped: (place) => (namingShown(place) === null ? pulled(place, false) : namingShut(place)),
  menu_row_tapped: (place, { row }) => changed(place, (menu) => rowTapped(menu, row)),
  buy_credits_tapped: (place) => changed(place, () => ({ out: true, row: "credits" })),
};

const pulled = (place: Place, out: boolean) => changed(place, (menu) => ({ ...menu, out }));

function changed(place: Place, change: (menu: MenuPart) => MenuPart): Step {
  return place.kind === "in_session"
    ? { place: { ...place, menu: change(place.menu) }, effects: [] }
    : unchanged(place);
}

export interface MenuRowShown {
  readonly name: MenuRow;
  readonly tapped: Happening;
}

export interface MenuShown {
  readonly out: boolean;
  readonly group: string;
  readonly status: string;
  readonly speaks: string;
  readonly micOn: boolean;
  readonly micAsks: string | null;
  readonly rows: readonly MenuRowShown[];
  readonly open: MenuRow | null;
}

export function menuShown(place: Place): MenuShown | null {
  if (place.kind !== "in_session" || place.recorder.kind === "waiting") {
    return null;
  }
  const { here } = place;
  return {
    out: place.menu.out,
    group: place.session.group_name,
    status: here === 0 ? "Translating" : `Translating · ${here} here`,
    speaks: place.speaks === null ? "Choose one" : nameOf(place.speaks),
    micOn: micWanted(place.recorder),
    micAsks: place.recorder.kind === "reading" ? whereSoundGoes(place.session.hosting) : null,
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
  return menuShown(place)?.out === true;
}

export interface MenuInSession {
  readonly place: PlaceOf<"in_session">;
  readonly shown: MenuShown;
}

export function menuInSession(place: Place): MenuInSession | null {
  const shown = menuShown(place);
  return place.kind === "in_session" && shown !== null ? { place, shown } : null;
}

export function isCovered(place: Place): boolean {
  return namingShown(place) !== null || menuIsOut(place);
}

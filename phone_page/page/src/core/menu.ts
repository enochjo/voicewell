import { moneyShown } from "./account";
import { namingShown, namingShut } from "./conversation";
import type { Happening, MenuHappening } from "./happening";
import { type PageHeld, pageIn } from "./held";
import { nameOf } from "./languages";
import { membershipShown } from "./membership";
import { micWanted } from "./mic";
import { type MenuPart, type MenuRow, type OpeningRow, type Place, rowTapped } from "./place";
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
  readonly rows: readonly (readonly MenuRowShown[])[];
  readonly open: MenuRow | null;
}

export function menuShown(page: PageHeld): MenuShown | null {
  const { place, signIn } = pageIn(page);
  const shown = menuOf(place);
  if (shown === null) {
    return null;
  }
  const missing: readonly MenuRow[] = [
    ...(membershipShown(page) === null ? (["member"] as const) : []),
    ...(moneyShown(signIn) === null ? (["credits"] as const) : []),
  ];
  return { ...shown, rows: shown.rows.map((rows) => rows.filter(({ name }) => !missing.includes(name))) };
}

export function menuOf(place: Place): MenuShown | null {
  if (place.kind !== "in_session" || place.recorder.kind === "waiting") {
    return null;
  }
  return {
    out: place.menu.out,
    group: place.session.group_name,
    status: `${place.here} here`,
    speaks: place.speaks === null ? "Choose one" : nameOf(place.speaks),
    micOn: micWanted(place.recorder),
    rows:
      place.session.kind === "hosting"
        ? [
            [
              opening("language"),
              micRow,
              opening("invite"),
              ...(place.session.costs_credits ? [opening("credits")] : []),
            ],
            [opening("end")],
          ]
        : [[opening("language"), micRow, opening("invite"), opening("member")]],
    open: place.menu.row,
  };
}

const micRow: MenuRowShown = { name: "mic", tapped: { kind: "mic_tapped" } };

function opening(row: OpeningRow): MenuRowShown {
  return { name: row, tapped: { kind: "menu_row_tapped", row } };
}

export function menuIsOut(place: Place): boolean {
  return menuOf(place)?.out === true;
}

export function isCovered(place: Place): boolean {
  return namingShown(place) !== null || menuIsOut(place);
}

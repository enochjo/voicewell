import type { MenuHappening } from "./happening";
import { nameOf } from "./languages";
import { micWanted } from "./mic";
import type { MenuPart, MenuRow, Place } from "./place";
import { type Handlers, type Step, unchanged } from "./step";

export const menuShut: MenuPart = { out: false, row: null };

export const menuHandlers: Handlers<MenuHappening> = {
  menu_pulled: (place, { out }) => changed(place, (menu) => ({ ...menu, out })),
  menu_row_tapped: (place, { row }) => changed(place, (menu) => ({ ...menu, row: menu.row === row ? null : row })),
  buy_credits_tapped: (place) => changed(place, () => ({ out: true, row: "credits" })),
};

function changed(place: Place, change: (menu: MenuPart) => MenuPart): Step {
  return place.kind === "in_session"
    ? { place: { ...place, menu: change(place.menu) }, effects: [] }
    : unchanged(place);
}

export interface MenuShown {
  readonly out: boolean;
  readonly group: string;
  readonly status: string;
  readonly speaks: string;
  readonly micOn: boolean;
  readonly rows: readonly (MenuRow | "mic")[];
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
    rows: place.session.hosting
      ? ["language", "mic", "invite", "credits", "end"]
      : ["language", "mic", "invite", "member"],
    open: place.menu.row,
  };
}

// The Menu of a session: pulled out and pushed in, its rows, and what each says.
import { nameOf } from "./languages";
import { micWanted } from "./mic";
import type { Place } from "./place";
import { type Handlers, type Step, unchanged } from "./step";

/** @public A row of a session's Menu that opens in place. */
export type MenuRow = "language" | "invite" | "credits" | "end" | "member";

/** The Menu: whether it is `out`, and its open `row`, kept while it is in. */
export interface MenuPart {
  readonly out: boolean;
  readonly row: MenuRow | null;
}

/** The Menu as a session begins. */
export const menuShut: MenuPart = { out: false, row: null };

/** Something that happened to the Menu. */
export type MenuHappening =
  // The person pulled the Menu `out`, or pushed it back in.
  | { readonly kind: "menu_pulled"; readonly out: boolean }
  // The person tapped `row`, which opens it in place of any other, or shuts it.
  | { readonly kind: "menu_row_tapped"; readonly row: MenuRow }
  // The person tapped Buy Credits where Voicewell says they are low.
  | { readonly kind: "buy_credits_tapped" };

/** What the page does on each: nothing once the session is over, as it may end just as its Menu is tapped. */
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

/** What the Menu says. */
export interface MenuShown {
  readonly out: boolean;
  readonly group: string;
  // That the session translates, and how many Phones are in it once told.
  readonly status: string;
  readonly speaks: string;
  // Whether the mic is on, or coming on.
  readonly micOn: boolean;
  // Its rows, in order, and the one open.
  readonly rows: readonly (MenuRow | "mic")[];
  readonly open: MenuRow | null;
}

/** @public What the Menu says on `place`. Only a live session that has been joined has one. */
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

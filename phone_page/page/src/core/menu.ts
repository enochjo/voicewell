import { type BuyingShown, moneyShown } from "./account";
import { namingShown, namingShut } from "./conversation";
import type { Happening, MenuHappening } from "./happening";
import { type PageHeld, pageIn } from "./held";
import { type InviteShown, inviteShown } from "./invitation";
import { type LanguageShown, languagesShown, spokenOn } from "./languages";
import { type MembershipShown, membershipShown } from "./membership";
import { micWanted } from "./mic";
import { type MenuPart, type MenuRow, type OpeningRow, type Place, type PlaceOf, rowTapped } from "./place";
import type { SignInState } from "./sign_in";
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

export type MenuRowShown =
  | { readonly name: "mic" | "end"; readonly tapped: Happening }
  | { readonly name: "language"; readonly tapped: Happening; readonly languages: readonly LanguageShown[] }
  | { readonly name: "invite"; readonly tapped: Happening; readonly invite: InviteShown }
  | { readonly name: "credits"; readonly tapped: Happening; readonly credits: string; readonly buying: BuyingShown }
  | { readonly name: "credits"; readonly tapped: null; readonly credits: string; readonly buying: null }
  | { readonly name: "member"; readonly tapped: Happening; readonly membership: MembershipShown };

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
  if (!hasMenu(place)) {
    return null;
  }
  const { session } = place;
  const forAll: readonly MenuRowShown[] = [
    { ...opening("language"), languages: languagesShown(page) },
    { name: "mic", tapped: { kind: "mic_tapped" } },
    { ...opening("invite"), invite: inviteShown(page) },
  ];
  return {
    out: place.menu.out,
    group: session.group_name,
    status: `${place.here} here`,
    speaks: spokenOn(place.speaks),
    micOn: micWanted(place.recorder),
    rows:
      session.kind === "hosting"
        ? [[...forAll, ...(session.costs_credits ? creditsRow(signIn) : [])], [opening("end")]]
        : [[...forAll, ...memberRow(place, signIn)]],
    open: place.menu.row,
  };
}

export function hasMenu(place: Place): place is PlaceOf<"in_session"> {
  return place.kind === "in_session" && place.recorder.kind !== "waiting";
}

function creditsRow(signIn: SignInState): readonly MenuRowShown[] {
  const money = moneyShown(signIn);
  if (money === null) {
    return [];
  }
  const { credits, buying } = money;
  return [
    buying === null ? { name: "credits", tapped: null, credits, buying } : { ...opening("credits"), credits, buying },
  ];
}

function memberRow(place: PlaceOf<"in_session">, signIn: SignInState): readonly MenuRowShown[] {
  const membership = membershipShown(place, signIn);
  return membership === null ? [] : [{ ...opening("member"), membership }];
}

function opening<Row extends OpeningRow>(name: Row) {
  return { name, tapped: { kind: "menu_row_tapped", row: name } } as const;
}

export function menuIsOut(place: Place): boolean {
  return hasMenu(place) && place.menu.out;
}

export function isCovered(place: Place): boolean {
  return namingShown(place) !== null || menuIsOut(place);
}

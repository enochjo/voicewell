import { accountShown, type BuyingShown, type DeletionShown, type MoneyShown } from "../page/src/core/account";
import { type AccountRowShown, accountRowsShown } from "../page/src/core/account_rows";
import type { Happening } from "../page/src/core/happening";
import type { PageHeld } from "../page/src/core/held";
import { inviteShown } from "../page/src/core/invitation";
import { pageShown } from "../page/src/core/joining";
import { languagesShown } from "../page/src/core/languages";
import { membersShown } from "../page/src/core/members";
import { membershipShown } from "../page/src/core/membership";
import { menuShown } from "../page/src/core/menu";
import type { AccountRow, MenuRow, StartOpen } from "../page/src/core/place";
import { rememberedShown } from "../page/src/core/remembered";
import type { RemovalShown } from "../page/src/core/removal";
import { sessionShown } from "../page/src/core/session";
import type { GoogleButtonShown } from "../page/src/core/sign_in";
import { speechModelsShown } from "../page/src/core/speech_models";
import { newGroupShown, openShown, otherGroupsShown, startShown } from "../page/src/core/start";
import { startUpShown } from "../page/src/core/start_up";
import type { HostKey } from "../page/src/wire/keys";
import type { LanguageCode } from "../page/src/wire/session_messages";
import { inSeoul } from "../played_page";

export interface Tap {
  readonly says: string;
  readonly happenings: readonly Happening[];
}

export interface TappedOn {
  readonly page: PageHeld;
  readonly address: string;
  readonly newKey: HostKey;
  readonly now: number;
}

type TapsOn = (on: TappedOn) => readonly Tap[];

const tap = (says: string, happening: Happening): Tap => ({ says, happenings: [happening] });
const when = (offered: boolean, ...taps: readonly Tap[]): readonly Tap[] => (offered ? taps : []);

export const hasGroup = (page: PageHeld): boolean => startShown(page).group?.opens === "groups";

export const isAtStart = (page: PageHeld): boolean => pageShown(page).kind === "start";

export function tapsOn(on: TappedOn): readonly Tap[] {
  const shown = pageShown(on.page);
  switch (shown.kind) {
    case "unanswered":
      return [];
    case "invited":
      return [
        tap("the languages", { kind: "invited_languages_tapped" }),
        ...(shown.invited.choosing ? languageTaps(on) : []),
        ...when(shown.invited.ready, tap("Join session", { kind: "join_tapped" })),
      ];
    case "start":
      return startTaps(on);
    case "session":
      return sessionTaps(on);
  }
}

export const languageShownOn = (page: PageHeld): LanguageCode | null =>
  languagesShown(page).find(({ chosen }) => chosen)?.code ?? null;

const LANGUAGES_TRIED = 2;

const languageTaps: TapsOn = ({ page }) =>
  languagesShown(page)
    .slice(0, LANGUAGES_TRIED)
    .map(({ code, name }) => tap(name, { kind: "speaks_chosen", language: code }));

function googleTaps({ stage }: GoogleButtonShown): readonly Tap[] {
  return stage === "failed"
    ? [tap("Try again", { kind: "google_again_tapped" })]
    : [tap("Google's button", { kind: "google_signed_in", idToken: "id-token" })];
}

const panelTap = (opens: StartOpen, says: string) => tap(says, { kind: "panel_tapped", opens });

const NEW_GROUP_TAPS: readonly Tap[] = [
  panelTap("new_group", "Cancel"),
  ...["Choir", " "].map((name) => tap(`Create, named “${name}”`, { kind: "group_named", name })),
];

function startTaps(on: TappedOn): readonly Tap[] {
  const standing = removalsOn(on.page).filter(({ stage }) => stage === "waiting");
  const taps = [
    ...when(accountShown(on.page) !== null, panelTap("account", "the Account")),
    ...(openShown(on.page).panel === "account" ? accountTaps(on) : groupTaps(on)),
  ];
  return taps.map((each) => leaving(standing, each));
}

const groupTaps: TapsOn = (on) => {
  const { page } = on;
  const newGroup = newGroupShown(page);
  if (newGroup !== null) {
    return when(!newGroup.making, ...NEW_GROUP_TAPS);
  }
  const { group, button } = startShown(page);
  const { leaf } = openShown(page);
  const others = otherGroupsShown(page);
  return [
    ...(group === null || group.opens === null ? [] : [panelTap(group.opens, "the Group")]),
    panelTap("languages", "the language"),
    ...(others === null
      ? []
      : [
          panelTap("new_group", "Create Group"),
          ...others.map((other) => tap(other.name, { kind: "group_chosen", group: other })),
        ]),
    ...(leaf === null ? [] : IN_PANEL[leaf](on)),
    ...startButtonTaps(button, on),
  ];
};

function leaving(standing: readonly RemovalShown[], { says, happenings }: Tap): Tap {
  const isIt = ({ of }: RemovalShown) =>
    happenings.some((each) => each.kind === "removal_tapped" && JSON.stringify(each.of) === JSON.stringify(of));
  return { says, happenings: standing.every(isIt) ? happenings : [{ kind: "elsewhere_tapped" }, ...happenings] };
}

function startButtonTaps(button: ReturnType<typeof startShown>["button"], { newKey, now }: TappedOn): readonly Tap[] {
  switch (button?.kind) {
    case undefined:
      return [];
    case "google":
      return googleTaps(button);
    case "host_link":
      return [];
    case "start":
      return when(button.ready, tap("Start session", { kind: "start_tapped", key: newKey, at: now }));
  }
}

function memberRemovals(page: PageHeld): readonly RemovalShown[] {
  const members = membersShown(page);
  return members === null ? [] : [...members.others.map(({ removal }) => removal), members.own];
}

const refundsOn = (refund: MoneyShown["refund"] | undefined): readonly RemovalShown[] =>
  refund?.button ? [refund.button] : [];

export const removalsOn = (page: PageHeld): readonly RemovalShown[] => [
  ...refundsOn(accountShown(page)?.money?.refund),
  ...rememberedShown(page).map(({ removal }) => removal),
  ...memberRemovals(page),
];

const removalTaps = (removals: readonly RemovalShown[]) =>
  removals
    .filter(({ stage }) => stage !== "asking")
    .map(({ of, says, stage }) => tap(stage === "waiting" ? `the red ${says}` : says, { kind: "removal_tapped", of }));

function modelsTaps(page: PageHeld): readonly Tap[] {
  const shown = speechModelsShown(page);
  if (shown === null) {
    return [];
  }
  const row = panelTap("models", "Models");
  if (openShown(page).panel !== "models") {
    return [row];
  }
  return [
    row,
    ...shown.kinds.flatMap(({ kind, name, sizes, chosen }) =>
      sizes
        .filter((size) => size !== chosen)
        .map((size) => tap(`${name} ${size}`, { kind: "model_size_chosen", of: kind, size })),
    ),
    ...when(shown.cards !== null, tap("the row of Cards", { kind: "cards_tapped" })),
  ];
}

const IN_PANEL: Readonly<Record<NonNullable<ReturnType<typeof openShown>["leaf"]>, TapsOn>> = {
  groups: ({ page }) => removalTaps(memberRemovals(page)),
  rows: (on) => [...when(openShown(on.page).panel === "languages", ...languageTaps(on)), ...modelsTaps(on.page)],
};

const accountTaps: TapsOn = ({ page }) => {
  const { row: open } = openShown(page);
  const rows = accountRowsOn(page);
  return [
    tap("Sign out", { kind: "sign_out_tapped" }),
    ...rows.map(({ row }) => tap(`the row ${row.replaceAll("_", " ")}`, { kind: "account_row_tapped", row })),
    ...rows.filter(({ row }) => row === open).flatMap(({ holds }) => holds),
  ];
};

interface RowPlayed {
  readonly row: AccountRow;
  readonly holds: readonly Tap[];
}

export const accountRowsOn = (page: PageHeld): readonly RowPlayed[] =>
  (accountRowsShown(page, inSeoul) ?? []).flatMap(rowPlayed);

function rowPlayed(shown: AccountRowShown): readonly RowPlayed[] {
  switch (shown.name) {
    case "credits":
      return shown.opens ? [{ row: shown.name, holds: creditsTaps(shown.money) }] : [];
    case "receipt":
      return [{ row: shown.name, holds: [] }];
    case "sign_out":
      return [];
    case "remembered":
      return [{ row: shown.name, holds: removalTaps(shown.people.map(({ removal }) => removal)) }];
    case "delete_account":
      return [{ row: shown.name, holds: deletionTaps(shown.deletion) }];
  }
}

const buyTaps = ({ offers }: BuyingShown): readonly Tap[] =>
  offers.map(({ pays }, offer) => tap(`Buy Credits for ${pays}`, { kind: "buy_tapped", offer }));

const creditsTaps = ({ buying, refund }: MoneyShown): readonly Tap[] => [
  ...(buying === null ? [] : buyTaps(buying)),
  ...removalTaps(refundsOn(refund)),
];

const deletionTaps = ({ ready, whichIsYou }: DeletionShown): readonly Tap[] =>
  ready
    ? [
        tap("the red Delete Account", { kind: "delete_account_tapped" }),
        ...whichIsYou.flatMap(({ people }) =>
          people.map(({ voice, isYou }) =>
            tap(isYou ? `${voice.name}, who isn't them` : `${voice.name}, who is them`, {
              kind: "own_voice_tapped",
              voice,
            }),
          ),
        ),
      ]
    : [];

const buyingOn = (page: PageHeld): BuyingShown | null => accountShown(page)?.money?.buying ?? null;

export const buysCredits = (page: PageHeld): boolean => buyingOn(page) !== null;

function sessionTaps(on: TappedOn): readonly Tap[] {
  const { naming, covered, conversation, voicesNameable, problems, ended } = sessionShown(on.page);
  const veil = tap("beside what is open", { kind: "veil_tapped" });
  if (naming !== null) {
    return [
      veil,
      tap("Remember this person", { kind: "remember_tapped" }),
      tap("Save, as Bob", { kind: "name_saved", name: "Bob" }),
    ];
  }
  if (covered) {
    return [veil, ...menuTaps(on)];
  }
  return [
    ...menuTaps(on),
    ...inviteTaps(on),
    ...startUpTaps(on),
    ...(conversation?.feed ?? []).flatMap(({ bubble: { id, original, voice }, opensRun }) => [
      ...when(original !== null, tap(`Bubble ${id}`, { kind: "bubble_tapped", bubble: id })),
      ...when(
        voicesNameable && voice !== null && opensRun,
        tap(`the circle of Bubble ${id}`, { kind: "circle_tapped", bubble: id }),
      ),
    ]),
    ...(problems ?? []).flatMap(({ button }) =>
      button === null || button.tapped === null ? [] : [tap(button.label, button.tapped)],
    ),
    ...when(ended, tap("Done", { kind: "done_tapped" })),
  ];
}

const startUpTaps: TapsOn = ({ page, now }) => {
  const shown = startUpShown(page, now);
  switch (shown?.kind) {
    case undefined:
      return [];
    case "filling":
      return when(shown.cancellable, tap("Cancel", { kind: "cancel_tapped" }));
    case "ready":
      return [tap("Join session", { kind: "join_tapped" })];
  }
};

const inviteTaps: TapsOn = ({ page, address }) => {
  const { stands, sends } = inviteShown(page, address);
  return stands && sends !== null
    ? [
        tap("Share link", { kind: "share_link_tapped", link: sends }),
        tap("Copy link", { kind: "copy_link_tapped", link: sends }),
      ]
    : [];
};

function menuTaps(on: TappedOn): readonly Tap[] {
  const menu = menuShown(on.page);
  if (menu === null) {
    return [];
  }
  const tab = tap(menu.out ? "the Menu's tab, to shut it" : "the Menu's tab", { kind: "menu_pulled", out: !menu.out });
  const rows = menu.rows.flat().filter(({ name }) => name !== "credits" || buysCredits(on.page));
  const open = rows.find(({ name }) => name === menu.open);
  return menu.out
    ? [
        tab,
        ...rows.map(({ name, tapped }) => tap(`the Menu's row ${name}`, tapped)),
        ...(open === undefined ? [] : IN_MENU[open.name](on)),
      ]
    : [tab];
}

const IN_MENU: Readonly<Record<MenuRow, TapsOn>> = {
  language: languageTaps,
  mic: () => [],
  invite: inviteTaps,
  credits: ({ page }) => {
    const buying = buyingOn(page);
    return buying === null ? [] : buyTaps(buying);
  },
  end: () => [tap("End for everyone", { kind: "end_confirmed" })],
  member: ({ page }) => {
    const button = membershipShown(page)?.button ?? null;
    switch (button?.kind) {
      case undefined:
        return [];
      case "google":
        return googleTaps(button);
      case "become_a_member":
        return when(button.ready, tap("Become a Member", { kind: "become_member_tapped" }));
    }
  },
};

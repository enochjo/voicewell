import type { AccountId, Group, GroupId, HostKey } from "../wire/front_desk_asks";
import type { Effect } from "./effect";
import {
  type AnswerTo,
  ASKED_AGAIN_AFTER_SECONDS,
  type AskEffect,
  asking,
  askingLater,
  type Replied,
  STILL_UNREACHED,
} from "./front_desk";
import type { AccountRow, Reported, StartHappening, StartOpen } from "./happening";
import { type PageHeld, pageIn, placeIn } from "./held";
import { CHOOSE_FIRST, spokenOn } from "./languages";
import { changes, type StepTo, stays } from "./machine";
import { atStart, type LeadsPlaceTo, opensMembers, type Place, type PlaceOf, signedOutOn } from "./place";
import { isAsking, rowSays } from "./row_ask";
import { accountIn, type GoogleButtonShown, googleButtonOf, type SignInAt, type SignInState } from "./sign_in";
import {
  type Handlers,
  mayComeLate,
  mayComeLateAndStill,
  onlyHappensAt,
  type PlaceAnswers,
  type PlaceHandler,
} from "./step";

export function cancelling(from: LeadsPlaceTo<"start">, hostKey: HostKey): StepTo<PlaceOf<"start">> {
  return atStart(from, { problem: null, cancelling: hostKey }, [askingToEnd(hostKey)]);
}

export function askingToEnd(hostKey: HostKey): AskEffect {
  return asking({ kind: "end_or_cancel", host_key: hostKey });
}

export const startHandlers: Handlers<StartHappening> = {
  panel_tapped: onlyHappensAt({
    start: (place, { opens }) => {
      const open = place.open === opens ? null : opens;
      return changes(place, opensMembers(opens) ? { open, member: null } : { open }, []);
    },
  }),
  account_row_tapped: onlyHappensAt({
    start: (place, { row }) => changes(place, { row: place.row === row ? null : row }, []),
  }),
  group_chosen: onlyHappensAt({ start: (place) => changes(place, { open: null }, []) }),
};

export const signInChanged: PlaceHandler<readonly [change: { readonly was: SignInState; readonly now: SignInState }]> =
  mayComeLate({
    start: (place, { was, now }) => {
      if (accountIn(was) !== null && accountIn(now) === null) {
        return signedOutOn(place);
      }
      return opensMembers(place.open) && was.group?.id !== now.group?.id
        ? changes(place, { open: null }, [])
        : stays(place, []);
    },
  });

export const startAnswers: PlaceAnswers<"make_group" | "end_or_cancel"> = {
  make_group: mayComeLate({
    start: (place, answer) =>
      answer?.kind === "group_made" && isPickingGroup(place.open)
        ? changes(place, { open: null }, [])
        : stays(place, []),
  }),
  end_or_cancel: mayComeLateAndStill(askingAgainToEnd, {
    start: (place, answer, to) => {
      const again = askingAgainToEnd(place, answer, to);
      return answer !== null && place.cancelling === to.asked.host_key
        ? changes(place, { cancelling: null }, again)
        : stays(place, again);
    },
  }),
};

function isPickingGroup(open: StartOpen | null): boolean {
  switch (open) {
    case "groups":
    case "new_group":
      return true;
    case "members":
    case "languages":
    case "account":
    case null:
      return false;
  }
}

function askingAgainToEnd(
  _: Place,
  answer: AnswerTo<"end_or_cancel"> | null,
  { asked }: Replied<"end_or_cancel">,
): readonly Effect[] {
  return answer === null ? [askingLater(asked, ASKED_AGAIN_AFTER_SECONDS)] : [];
}

type PanelsShown = Readonly<Record<StartOpen, boolean>>;

export interface OpenShown {
  readonly panel: StartOpen | null;
  readonly isOpen: PanelsShown;
  readonly row: AccountRow | null;
  readonly deleting: boolean;
  readonly member: AccountId | null;
}

const NONE_OPEN: PanelsShown = {
  groups: false,
  new_group: false,
  members: false,
  languages: false,
  account: false,
};

function whichIsOpen(open: StartOpen | null): PanelsShown {
  switch (open) {
    case "groups":
      return { ...NONE_OPEN, groups: true };
    case "new_group":
      return { ...NONE_OPEN, new_group: true };
    case "members":
      return { ...NONE_OPEN, members: true };
    case "languages":
      return { ...NONE_OPEN, languages: true };
    case "account":
      return { ...NONE_OPEN, account: true };
    case null:
      return NONE_OPEN;
  }
}

export function openShown(page: PageHeld): OpenShown {
  const { open, row, member } = placeIn(page, "start");
  return { panel: open, isOpen: whichIsOpen(open), row, deleting: isDeleting(row), member: member?.row.of ?? null };
}

function isDeleting(row: AccountRow | null): boolean {
  switch (row) {
    case "delete_account":
      return true;
    case "credits":
    case "receipt":
    case "refund":
    case "voices":
    case null:
      return false;
  }
}

export interface StartShown {
  readonly group: { readonly name: string; readonly tapped: Reported | null; readonly open: boolean } | null;
  readonly speaks: string;
  readonly problem: string | null;
  readonly button: GoogleButtonShown | { readonly kind: "start"; readonly ready: boolean };
}

export function startShown(page: PageHeld): StartShown {
  const place = placeIn(page, "start");
  const { signIn } = pageIn(page);
  return {
    group: groupPicked(place, signIn),
    speaks: spokenOn(place.speaks),
    problem: inTheWay(place, signIn) ?? place.problem,
    button: buttonOffered(place, signIn),
  };
}

function groupPicked({ open }: PlaceOf<"start">, signIn: SignInState): StartShown["group"] {
  switch (signIn.kind) {
    case "checking":
      return signIn.mark === null ? null : { name: signIn.group?.name ?? "your Group", tapped: null, open: false };
    case "signing_in":
    case "signed_out":
      return null;
    case "signed_in": {
      if (signIn.group === null) {
        return { name: "a new Group", tapped: opening("new_group"), open: isPickingGroup(open) };
      }
      const opens = opensFrom(open);
      return { name: signIn.group.name, tapped: opening(opens), open: open === opens };
    }
  }
}

const opening = (opens: StartOpen): Reported => ({ kind: "panel_tapped", opens });

function opensFrom(open: StartOpen | null): StartOpen {
  switch (open) {
    case "new_group":
    case "members":
      return open;
    case "groups":
    case "languages":
    case "account":
    case null:
      return "groups";
  }
}

function buttonOffered({ speaks, cancelling: ending }: PlaceOf<"start">, signIn: SignInState): StartShown["button"] {
  switch (signIn.kind) {
    case "checking":
    case "signing_in":
      return { kind: "start", ready: false };
    case "signed_out":
      return googleButtonOf(signIn);
    case "signed_in":
      return { kind: "start", ready: signIn.group !== null && speaks !== null && ending === null };
  }
}

function inTheWay(place: PlaceOf<"start">, signIn: SignInState): string | null {
  if (place.cancelling !== null) {
    return "Ending your last session.";
  }
  switch (signIn.kind) {
    case "checking":
    case "signing_in":
      return signIn.silent ? STILL_UNREACHED : null;
    case "signed_out":
      return null;
    case "signed_in":
      return rowSays(signIn.newGroup, null) ?? notReady(place, signIn);
  }
}

function notReady({ speaks }: PlaceOf<"start">, { group }: SignInAt<"signed_in">): string | null {
  if (group === null) {
    return "Create a Group first.";
  }
  return speaks === null ? CHOOSE_FIRST : null;
}

export function groupsShown(page: PageHeld): {
  readonly groups: readonly (Group & { readonly chosen: boolean })[];
  readonly chosen: GroupId | null;
  readonly making: boolean;
  readonly membersReady: boolean;
} {
  const account = accountIn(pageIn(page).signIn);
  if (account === null) {
    return { groups: [], chosen: null, making: false, membersReady: false };
  }
  const chosen = account.group?.id ?? null;
  const groups = account.groups.map((group) => ({ ...group, chosen: group.id === chosen }));
  return { groups, chosen, making: isAsking(account.newGroup), membersReady: groups.some((group) => group.chosen) };
}

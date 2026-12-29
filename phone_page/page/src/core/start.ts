import type { AccountId, Group, GroupId, HostKey, MadeName } from "../wire/front_desk_asks";
import { askingLater, type Effect } from "./effect";
import { type AnswerTo, ASKED_AGAIN_AFTER_SECONDS, type AskEffect, asking, type Replied } from "./front_desk";
import { groupIn } from "./group_picked";
import type { AccountRow, StartHappening, StartOpen } from "./happening";
import { type PageHeld, pageIn, placeIn } from "./held";
import { CHOOSE_FIRST, spokenOn } from "./languages";
import { isEnding, lastEnded, lastEnding, lastSays } from "./last_session";
import { changes, opened, openIn, type StepTo, shut, stays } from "./machine";
import { unreachedSays } from "./patience";
import { atStart, opensMembers, type Place, type PlaceOf, signedOutOn } from "./place";
import { isAsking, rowSays } from "./row_ask";
import { rowIn, rowShut } from "./row_open";
import { accountIn, type GoogleButtonShown, googleButtonOf, type SignInAt, type SignInState } from "./sign_in";
import {
  type Handlers,
  mayComeLate,
  mayComeLateAndStill,
  onlyHappensAt,
  type PlaceAnswers,
  type PlaceHandler,
} from "./step";

export function cancelling(from: Parameters<typeof atStart>[0], hostKey: HostKey): StepTo<PlaceOf<"start">> {
  return atStart(from, lastEnding(hostKey), [askingToEnd(hostKey)]);
}

export function askingToEnd(hostKey: HostKey): AskEffect {
  return asking({ kind: "end_or_cancel", host_key: hostKey });
}

export const startHandlers: Handlers<StartHappening> = {
  panel_tapped: onlyHappensAt({
    start: (place, { opens }) => {
      const { open, member } = place;
      return changes(
        place,
        {
          open: open.kind === opens ? shut(open) : opened(open, opens),
          member: opensMembers(opens) ? rowShut(member) : stays(member, []),
        },
        [],
      );
    },
  }),
  account_row_tapped: onlyHappensAt({
    start: (place, { row }) =>
      changes(place, { row: place.row.kind === row ? shut(place.row) : opened(place.row, row) }, []),
  }),
  group_chosen: onlyHappensAt({ start: (place) => changes(place, { open: shut(place.open) }, []) }),
};

interface SignInNoted {
  readonly isSignedIn: boolean;
  readonly group: GroupId | null;
}

export const signInNoted = (signIn: SignInState): SignInNoted => ({
  isSignedIn: accountIn(signIn) !== null,
  group: groupIn(signIn.group)?.id ?? null,
});

export const signInChanged: PlaceHandler<readonly [Readonly<Record<"was" | "now", SignInNoted>>]> = mayComeLate({
  start: (place, { was, now }) => {
    if (was.isSignedIn && !now.isSignedIn) {
      return signedOutOn(place);
    }
    return opensMembers(place.open.kind) && was.group !== now.group
      ? changes(place, { open: shut(place.open) }, [])
      : stays(place, []);
  },
});

export const startAnswers: PlaceAnswers<"make_group" | "end_or_cancel"> = {
  make_group: mayComeLate({
    start: (place, answer) =>
      answer?.kind === "group_made" && isPickingGroup(place.open.kind)
        ? changes(place, { open: shut(place.open) }, [])
        : stays(place, []),
  }),
  end_or_cancel: mayComeLateAndStill(askingAgainToEnd, {
    start: (place, answer, to) => {
      const again = askingAgainToEnd(place, answer, to);
      return answer === null
        ? stays(place, again)
        : changes(place, { last: lastEnded(place.last, to.asked.host_key) }, again);
    },
  }),
};

function isPickingGroup(open: StartOpen | "shut"): boolean {
  switch (open) {
    case "groups":
    case "new_group":
      return true;
    case "members":
    case "languages":
    case "account":
    case "shut":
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
  readonly member: AccountId | null;
}

const NONE_OPEN: PanelsShown = {
  groups: false,
  new_group: false,
  members: false,
  languages: false,
  account: false,
};

function whichIsOpen(open: StartOpen | "shut"): PanelsShown {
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
    case "shut":
      return NONE_OPEN;
  }
}

export function openShown(page: PageHeld): OpenShown {
  const { open, row, member } = placeIn(page, "start");
  return {
    panel: openIn(open),
    isOpen: whichIsOpen(open.kind),
    row: openIn(row),
    member: rowIn(member)?.row.of ?? null,
  };
}

interface PickShown {
  readonly panel: StartOpen;
  readonly open: boolean;
}

interface StartShown {
  readonly group: { readonly name: MadeName | "your Group" | "a new Group"; readonly picks: PickShown | null } | null;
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
    problem: inTheWay(place, signIn) ?? lastSays(place.last),
    button: buttonOffered(place, signIn),
  };
}

function groupPicked({ open }: PlaceOf<"start">, signIn: SignInState): StartShown["group"] {
  switch (signIn.kind) {
    case "checking":
      return { name: groupIn(signIn.group)?.name ?? "your Group", picks: null };
    case "checking_nobody":
    case "signing_in":
    case "signed_out":
      return null;
    case "signed_in": {
      const group = groupIn(signIn.group);
      if (group === null) {
        return { name: "a new Group", picks: { panel: "new_group", open: isPickingGroup(open.kind) } };
      }
      const panel = opensFrom(open.kind);
      return { name: group.name, picks: { panel, open: open.kind === panel } };
    }
  }
}

function opensFrom(open: StartOpen | "shut"): StartOpen {
  switch (open) {
    case "new_group":
    case "members":
      return open;
    case "groups":
    case "languages":
    case "account":
    case "shut":
      return "groups";
  }
}

function buttonOffered({ speaks, last }: PlaceOf<"start">, signIn: SignInState): StartShown["button"] {
  switch (signIn.kind) {
    case "checking":
    case "checking_nobody":
    case "signing_in":
      return { kind: "start", ready: false };
    case "signed_out":
      return googleButtonOf(signIn);
    case "signed_in":
      return { kind: "start", ready: groupIn(signIn.group) !== null && speaks !== null && !isEnding(last) };
  }
}

function inTheWay(place: PlaceOf<"start">, signIn: SignInState): string | null {
  if (isEnding(place.last)) {
    return lastSays(place.last);
  }
  switch (signIn.kind) {
    case "checking":
    case "checking_nobody":
    case "signing_in":
      return unreachedSays(signIn.patience);
    case "signed_out":
      return null;
    case "signed_in":
      return rowSays(signIn.newGroup, null) ?? notReady(place, signIn);
  }
}

function notReady({ speaks }: PlaceOf<"start">, { group }: SignInAt<"signed_in">): string | null {
  if (groupIn(group) === null) {
    return "Create a Group first.";
  }
  return speaks === null ? CHOOSE_FIRST : null;
}

export function groupsShown(page: PageHeld): {
  readonly groups: readonly (Group & { readonly chosen: boolean })[];
  readonly chosen: { readonly group: GroupId; readonly membersReady: boolean } | null;
  readonly making: boolean;
} {
  const account = accountIn(pageIn(page).signIn);
  if (account === null) {
    return { groups: [], chosen: null, making: false };
  }
  const group = groupIn(account.group)?.id ?? null;
  const groups = account.told.groups.map((each) => ({ ...each, chosen: each.id === group }));
  const membersReady = groups.some(({ chosen }) => chosen);
  return { groups, chosen: group === null ? null : { group, membersReady }, making: isAsking(account.newGroup) };
}

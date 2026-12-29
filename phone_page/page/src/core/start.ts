import type { AccountId, Group, GroupId, HostKey } from "../wire/front_desk_asks";
import {
  type AnswerTo,
  ASKED_AGAIN_AFTER_SECONDS,
  type AskEffect,
  asking,
  askingLater,
  type Replied,
  STILL_UNREACHED,
} from "./front_desk";
import type { StartHappening } from "./happening";
import { type PageHeld, pageIn, placeIn } from "./held";
import { CHOOSE_FIRST, spokenOn } from "./languages";
import {
  type AccountRow,
  atStart,
  isOnMembers,
  type LeadsPlaceTo,
  type Place,
  type PlaceOf,
  type StartOpen,
  signedOutOn,
} from "./place";
import { isAsking, rowSays } from "./row_ask";
import { accountIn, type GoogleButtonShown, googleButtonOf, type SignInAt, type SignInState } from "./sign_in";
import {
  type Effect,
  type Handlers,
  mayComeLate,
  mayComeLateAndStill,
  onlyHappensAt,
  type PlaceAnswers,
  type PlaceHandler,
  type StepTo,
} from "./step";

export function cancelling(from: LeadsPlaceTo<"start">, hostKey: HostKey): StepTo<PlaceOf<"start">> {
  return { to: { ...atStart(from, null), cancelling: hostKey }, effects: [askingToEnd(hostKey)] };
}

export function askingToEnd(hostKey: HostKey): AskEffect {
  return asking({ kind: "end_or_cancel", host_key: hostKey });
}

export const startHandlers: Handlers<StartHappening> = {
  panel_tapped: onlyHappensAt({
    start: (place, { opens }) => {
      const member = memberOnceOpen(place, opens);
      return { to: { ...place, open: place.open === opens ? null : opens, member }, effects: [] };
    },
  }),
  account_row_tapped: onlyHappensAt({
    start: (place, { row }) => ({ to: { ...place, row: place.row === row ? null : row }, effects: [] }),
  }),
  group_chosen: onlyHappensAt({ start: (place) => ({ to: { ...place, open: null }, effects: [] }) }),
};

function memberOnceOpen({ member }: PlaceOf<"start">, opens: StartOpen): PlaceOf<"start">["member"] {
  switch (opens) {
    case "members":
      return null;
    case "groups":
    case "new_group":
    case "languages":
    case "account":
      return member;
  }
}

export const signInChanged: PlaceHandler<readonly [change: { readonly was: SignInState; readonly now: SignInState }]> =
  mayComeLate({
    start: (place, { was, now }) => {
      if (isSignedIn(was) && !isSignedIn(now)) {
        return { to: signedOutOn(place), effects: [] };
      }
      const isAnothers = isOnMembers(place) && was.group?.id !== now.group?.id;
      return { to: isAnothers ? { ...place, open: null } : place, effects: [] };
    },
  });

const isSignedIn = ({ kind }: SignInState) => kind === "signed_in";

export const startAnswers: PlaceAnswers<"make_group" | "end_or_cancel"> = {
  make_group: mayComeLate({
    start: (place, answer) => ({
      to: answer?.kind === "group_made" && isPickingGroup(place.open) ? { ...place, open: null } : place,
      effects: [],
    }),
  }),
  end_or_cancel: mayComeLateAndStill(askingAgainToEnd, {
    start: (place, answer, to) => ({
      to: answer !== null && place.cancelling === to.asked.host_key ? { ...place, cancelling: null } : place,
      effects: askingAgainToEnd(place, answer, to),
    }),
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

export interface OpenShown {
  readonly panel: StartOpen | null;
  readonly row: AccountRow | null;
  readonly member: AccountId | null;
}

export function openShown(page: PageHeld): OpenShown {
  const { open, row, member } = placeIn(page, "start");
  return { panel: open, row, member: member?.account ?? null };
}

interface PickShown {
  readonly panel: StartOpen;
  readonly open: boolean;
}

interface StartShown {
  readonly group: { readonly name: string; readonly picks: PickShown | null } | null;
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
      return signIn.mark === null ? null : { name: signIn.group?.name ?? "your Group", picks: null };
    case "signing_in":
    case "signed_out":
      return null;
    case "signed_in": {
      if (signIn.group === null) {
        return { name: "a new Group", picks: { panel: "new_group", open: open === "new_group" } };
      }
      const panel = opensFrom(open);
      return { name: signIn.group.name, picks: { panel, open: open === panel } };
    }
  }
}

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
  readonly chosen: { readonly group: GroupId; readonly membersReady: boolean } | null;
  readonly making: boolean;
} {
  const account = accountIn(pageIn(page).signIn);
  if (account === null) {
    return { groups: [], chosen: null, making: false };
  }
  const group = account.group?.id ?? null;
  const groups = account.groups.map((each) => ({ ...each, chosen: each.id === group }));
  const membersReady = groups.some(({ chosen }) => chosen);
  return { groups, chosen: group === null ? null : { group, membersReady }, making: isAsking(account.newGroup) };
}

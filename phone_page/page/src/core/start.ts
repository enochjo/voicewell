import type { Group } from "../wire/front_desk_asks";
import type { HostKey } from "../wire/keys";
import type { LanguageCode } from "../wire/session_messages";
import {
  type AnswerHandlers,
  ASKED_AGAIN_AFTER_SECONDS,
  type AskEffect,
  asking,
  askingLater,
  STILL_UNREACHED,
  UNREACHED,
} from "./front_desk";
import type { StartHappening } from "./happening";
import { type PageHeld, pageIn, placeIn } from "./held";
import { CHOOSE_FIRST, spokenOn } from "./languages";
import { membersShown } from "./members";
import type { AccountRow, AtStart, Place, PlaceOf, StartOpen, StartProblem } from "./place";
import type { SignInState, SignInWay } from "./sign_in";
import { assertShowing, type Handlers, type Step, unchanged } from "./step";

export function atStart({ speaks, problem }: Pick<AtStart, "speaks" | "problem">): AtStart {
  return { kind: "start", speaks, problem, open: null, row: null, cardsListed: false, cancelling: null };
}

export function cancelling(speaks: LanguageCode | null, hostKey: HostKey): Step {
  return { place: { ...atStart({ speaks, problem: null }), cancelling: hostKey }, effects: [askingToEnd(hostKey)] };
}

export function askingToEnd(hostKey: HostKey): AskEffect {
  return asking({ kind: "end_or_cancel", host_key: hostKey });
}

export const startHandlers: Handlers<StartHappening> = {
  panel_tapped: (place, { opens }) => {
    assertShowing(place, "start");
    return { place: { ...place, open: place.open === opens ? null : opens }, effects: [] };
  },
  account_row_tapped: (place, { row }) => {
    assertShowing(place, "start");
    return { place: { ...place, row: place.row === row ? null : row }, effects: [] };
  },
  cards_tapped: (place) => {
    assertShowing(place, "start");
    return { place: { ...place, cardsListed: !place.cardsListed }, effects: [] };
  },
  group_chosen: (place) => {
    assertShowing(place, "start");
    return { place: { ...place, open: null }, effects: [] };
  },
};

export function signInChangedOn(
  place: Place,
  { was, now }: { readonly was: SignInState; readonly now: SignInState },
): Place {
  if (place.kind !== "start") {
    return place;
  }
  if (was.kind === "signed_in" && now.kind !== "signed_in") {
    return { ...atStart({ speaks: place.speaks, problem: null }), cancelling: place.cancelling };
  }
  return place.open === "groups" && was.group?.id !== now.group?.id ? { ...place, open: null } : place;
}

export const startAnswers: AnswerHandlers<"make_group" | "end_or_cancel", Place, Step> = {
  make_group: (place, answer) =>
    answer?.kind === "group_made" && place.kind === "start" && (place.open === "groups" || place.open === "new_group")
      ? { place: { ...place, open: null }, effects: [] }
      : unchanged(place),
  end_or_cancel: (place, answer, { asked }) => {
    if (answer === null) {
      return { place, effects: [askingLater(asked, ASKED_AGAIN_AFTER_SECONDS)] };
    }
    return place.kind === "start" && place.cancelling === asked.host_key
      ? { place: { ...place, cancelling: null }, effects: [] }
      : unchanged(place);
  },
};

type LeafShown = "groups" | "rows";

export interface OpenShown {
  readonly panel: StartOpen | null;
  readonly leaf: LeafShown | null;
  readonly row: AccountRow | null;
  readonly cardsListed: boolean;
}

export function openShown(page: PageHeld): OpenShown {
  const { open, row, cardsListed } = placeIn(page, "start");
  return { panel: open, leaf: leafOpen(page, open), row, cardsListed };
}

function leafOpen(page: PageHeld, open: StartOpen | null): LeafShown | null {
  switch (open) {
    case null:
    case "languages":
    case "models":
    case "account":
      return "rows";
    case "groups":
      return membersShown(page) === null ? null : "groups";
    case "new_group":
      return null;
  }
}

export interface StartShown {
  readonly group: { readonly name: string; readonly opens: StartOpen | null; readonly open: boolean } | null;
  readonly speaks: string;
  readonly problem: string | null;
  readonly button: SignInWay | { readonly kind: "start"; readonly ready: boolean } | null;
  readonly stillEnding: string | null;
}

export function startShown(page: PageHeld): StartShown {
  const place = placeIn(page, "start");
  const { signIn } = pageIn(page);
  const ending = place.cancelling === null ? null : "Ending your last session. Keep this page open.";
  const shown = { group: groupPicked(place, signIn), speaks: spokenOn(place.speaks) };
  return takesStartsPlace(place.open)
    ? { ...shown, problem: null, button: null, stillEnding: ending }
    : {
        ...shown,
        problem: ending ?? problemShown(place, signIn),
        button: buttonOffered(place, signIn),
        stillEnding: null,
      };
}

const takesStartsPlace = (open: StartOpen | null): boolean => open === "account" || open === "new_group";

function groupPicked({ open }: PlaceOf<"start">, signIn: SignInState): StartShown["group"] {
  switch (signIn.kind) {
    case "checking":
      return signIn.mark === null ? null : { name: signIn.group?.name ?? "your Group", opens: null, open: false };
    case "signing_in":
    case "signed_out":
      return null;
    case "signed_in": {
      if (signIn.group === null) {
        return { name: "a new Group", opens: "new_group", open: open === "new_group" };
      }
      return { name: signIn.group.name, opens: "groups", open: open === "groups" };
    }
  }
}

function buttonOffered({ speaks, cancelling: ending }: PlaceOf<"start">, signIn: SignInState): StartShown["button"] {
  switch (signIn.kind) {
    case "checking":
    case "signing_in":
      return { kind: "start", ready: false };
    case "signed_out":
      return signIn.signsIn;
    case "signed_in":
      return { kind: "start", ready: signIn.group !== null && speaks !== null && ending === null };
  }
}

const OPEN_THE_HOST_LINK =
  "To start a session, open the Host link shown on the computer that runs Voicewell. To join one, open its Invite link.";

function problemShown(place: PlaceOf<"start">, signIn: SignInState): string | null {
  const needsGroup = signIn.kind === "signed_in" && signIn.group === null;
  return inTheWay(place, signIn) ?? (place.problem === null ? null : whatWentWrong(place.problem, needsGroup));
}

const NOT_A_MEMBER = {
  hasAnother: "You're no longer a Member of that Group. Start with another.",
  hasNone: "You're no longer a Member of that Group. Create one to start.",
};

export const ENDED_LINE = "Session ended";

function whatWentWrong(problem: StartProblem, needsGroup: boolean): string | null {
  switch (problem.kind) {
    case "not_a_member":
      return needsGroup ? NOT_A_MEMBER.hasNone : NOT_A_MEMBER.hasAnother;
    case "start_failed":
      return needsGroup ? null : problem.why;
    case "session_ended":
      return ENDED_LINE;
  }
}

function inTheWay(place: PlaceOf<"start">, signIn: SignInState): string | null {
  switch (signIn.kind) {
    case "checking":
    case "signing_in":
      return signIn.silent ? STILL_UNREACHED : null;
    case "signed_out":
      return signIn.signsIn.kind === "host_link" ? OPEN_THE_HOST_LINK : null;
    case "signed_in":
      return signIn.group !== null && place.speaks === null ? CHOOSE_FIRST : null;
  }
}

export function otherGroupsShown(page: PageHeld): readonly Group[] | null {
  const { signIn } = pageIn(page);
  return signIn.kind === "signed_in" && placeIn(page, "start").open === "groups"
    ? signIn.groups.filter(({ id }) => id !== signIn.group?.id)
    : null;
}

export interface NewGroupShown {
  readonly making: boolean;
  readonly note: string | null;
}

export function newGroupShown(page: PageHeld): NewGroupShown | null {
  const { signIn } = pageIn(page);
  if (signIn.kind !== "signed_in" || placeIn(page, "start").open !== "new_group") {
    return null;
  }
  const { newGroup } = signIn.asks;
  return { making: newGroup === "asking", note: newGroup === "unreached" ? UNREACHED : null };
}

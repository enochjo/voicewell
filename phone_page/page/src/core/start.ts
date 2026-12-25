import type { Group } from "../world/front_desk_asks";
import { type AnswerHandlers, ASKED_AGAIN_AFTER, type AskEffect, asking, stillUnreached } from "./front_desk";
import type { StartHappening } from "./happening";
import { chooseFirst, spokenOn } from "./languages";
import type { AtStart, Place, PlaceOf, StartOpen } from "./place";
import type { GoogleButtonStage, SignInState } from "./sign_in";
import { assertShowing, type Handlers, type Step, unchanged } from "./step";

export function atStart(speaks: string | null, problem: string | null = null): AtStart {
  return { kind: "start", speaks, problem, open: null, row: null, member: null, cancelling: null };
}

export function cancelling(speaks: string | null, hostKey: string): Step {
  return { place: { ...atStart(speaks), cancelling: hostKey }, effects: [askingToEnd(hostKey)] };
}

export function askingToEnd(hostKey: string): AskEffect {
  return asking({ kind: "end_or_cancel", host_key: hostKey });
}

export const startHandlers: Handlers<StartHappening> = {
  panel_tapped: (place, { opens }) => {
    assertShowing(place, "start");
    const member = opens === "members" ? null : place.member;
    return { place: { ...place, open: place.open === opens ? null : opens, member }, effects: [] };
  },
  account_row_tapped: (place, { row }) => {
    assertShowing(place, "start");
    return { place: { ...place, row: place.row === row ? null : row }, effects: [] };
  },
  group_chosen: (place) => {
    assertShowing(place, "start");
    return { place: { ...place, open: null }, effects: [] };
  },
};

export function signInChangedOn(place: Place, was: SignInState, now: SignInState): Place {
  if (place.kind !== "start") {
    return place;
  }
  if (was.kind === "signed_in" && now.kind !== "signed_in") {
    return { ...atStart(place.speaks), cancelling: place.cancelling };
  }
  return place.open === "members" && was.group?.id !== now.group?.id ? { ...place, open: null } : place;
}

export const startAnswers: AnswerHandlers<"make_group" | "end_or_cancel", Place, Step> = {
  make_group: (place, answer) =>
    answer?.kind === "group_made" && place.kind === "start" && (place.open === "groups" || place.open === "new_group")
      ? { place: { ...place, open: null }, effects: [] }
      : unchanged(place),
  end_or_cancel: (place, answer, asked) => {
    if (answer === null) {
      return { place, effects: [asking(asked, ASKED_AGAIN_AFTER)] };
    }
    return place.kind === "start" && place.cancelling === asked.host_key
      ? { place: { ...place, cancelling: null }, effects: [] }
      : unchanged(place);
  },
};

interface StartShown {
  readonly group: { readonly name: string; readonly opens: StartOpen | null; readonly open: boolean } | null;
  readonly speaks: string;
  readonly problem: string | null;
  readonly button:
    | { readonly kind: "google"; readonly clientId: string; readonly stage: GoogleButtonStage }
    | { readonly kind: "start"; readonly ready: boolean };
}

export function startShown(place: PlaceOf<"start">, signIn: SignInState): StartShown {
  const shown = {
    speaks: spokenOn(place.speaks),
    problem: place.problem ?? inTheWay(place, signIn),
  };
  const notReady = { kind: "start", ready: false } as const;
  switch (signIn.kind) {
    case "checking":
      return {
        ...shown,
        group: signIn.mark === null ? null : { name: signIn.group?.name ?? "your Group", opens: null, open: false },
        button: notReady,
      };
    case "signing_in":
      return { ...shown, group: null, button: notReady };
    case "signed_out":
      return {
        ...shown,
        group: null,
        button: { kind: "google", clientId: signIn.googleClientId, stage: signIn.googleButton },
      };
    case "signed_in": {
      const { group } = signIn;
      const inside = place.open === "new_group" || place.open === "members" ? place.open : "groups";
      const opens = group === null ? "new_group" : inside;
      return {
        ...shown,
        group: { name: group?.name ?? "a new Group", opens, open: place.open === opens },
        button: { kind: "start", ready: group !== null && place.speaks !== null && place.cancelling === null },
      };
    }
  }
}

function inTheWay(place: PlaceOf<"start">, signIn: SignInState): string | null {
  if (place.cancelling !== null) {
    return "Ending your last session.";
  }
  switch (signIn.kind) {
    case "checking":
    case "signing_in":
      return signIn.silent ? stillUnreached : null;
    case "signed_out":
      return null;
    case "signed_in":
      if (signIn.groupNote !== null) {
        return signIn.groupNote;
      }
      if (signIn.group === null) {
        return "Create a Group first.";
      }
      return place.speaks === null ? chooseFirst : null;
  }
}

export function groupsShown(signIn: SignInState): {
  readonly groups: readonly (Group & { readonly chosen: boolean })[];
  readonly making: boolean;
  readonly membersKnown: boolean;
} {
  if (signIn.kind !== "signed_in") {
    return { groups: [], making: false, membersKnown: false };
  }
  const groups = signIn.groups.map((group) => ({ ...group, chosen: group.id === signIn.group?.id }));
  const membersKnown = signIn.members.some(({ group }) => group === signIn.group?.id);
  return { groups, making: signIn.makingGroup, membersKnown };
}

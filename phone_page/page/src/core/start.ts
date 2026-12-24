// Start: the sentence saying what will start, the way to start it, and what is in the way of it.
import type { Group } from "../world/front_desk_asks";
import type { GroupChosen } from "./account";
import { type AnswerHandlers, ASKED_AGAIN_AFTER, type AskEffect, asking, stillUnreached } from "./front_desk";
import { chooseFirst, spokenOn } from "./languages";
import type { Place, PlaceOf } from "./place";
import type { SignIn } from "./sign_in";
import { assertShowing, type Handlers, type Step, unchanged } from "./step";

/** @public What Start's one panel opens on. */
export type StartOpen = "groups" | "new_group" | "languages" | "account";

/** @public A row of the Account that opens in place. */
export type AccountRow = "credits" | "receipt" | "refund" | "delete_account";

/** The page is at Start. */
export interface AtStart {
  readonly kind: "start";
  // The Target language chosen, or null for none yet.
  readonly speaks: string | null;
  // Why the last tap on Start session started none, in words.
  readonly problem: string | null;
  // What its panel is open on, null while shut.
  readonly open: StartOpen | null;
  // The Account's open row, kept while the panel is shut.
  readonly row: AccountRow | null;
  // The Host key of the last start or session, until the Front desk says it is ending. Nothing starts till then.
  readonly cancelling: string | null;
}

/** Start, its panel shut, speaking `speaks`; saying `problem`, why a session couldn't start, if one couldn't. */
export function atStart(speaks: string | null, problem: string | null = null): AtStart {
  return { kind: "start", speaks, problem, open: null, row: null, cancelling: null };
}

/** Start, starting nothing until the Front desk says that the start or session with `hostKey` is ending. */
export function cancelling(speaks: string | null, hostKey: string): Step {
  return { place: { ...atStart(speaks), cancelling: hostKey }, effects: [askingToEnd(hostKey)] };
}

/** Asking the Front desk to end the start or session with `hostKey`. */
export function askingToEnd(hostKey: string): AskEffect {
  return asking({ kind: "end_or_cancel", host_key: hostKey });
}

/** Something that happened on Start. */
export type StartHappening =
  // The person tapped what opens Start's panel on `opens`, or shuts it.
  | { readonly kind: "panel_tapped"; readonly opens: StartOpen }
  // The person tapped `row` of their Account, which opens it in place of any other, or shuts it.
  | { readonly kind: "account_row_tapped"; readonly row: AccountRow }
  | GroupChosen;

/** What the page does on each. */
export const startHandlers: Handlers<StartHappening> = {
  panel_tapped: (place, { opens }) => {
    assertShowing(place, "start");
    return { place: { ...place, open: place.open === opens ? null : opens }, effects: [] };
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

/** `place` once its person is signed out. Whoever signs in next is told nothing of the last one's start. */
export function signedOutOn(place: Place): Place {
  return place.kind === "start" ? { ...atStart(place.speaks), cancelling: place.cancelling } : place;
}

/** What the page does on each answer. */
export const startAnswers: AnswerHandlers<"make_group" | "end_or_cancel", Place, Step> = {
  // The new Group is the one to start for, so what it was made in shuts.
  make_group: (place, answer) =>
    answer?.kind === "group_made" && place.kind === "start" && (place.open === "groups" || place.open === "new_group")
      ? { place: { ...place, open: null }, effects: [] }
      : unchanged(place),
  // Any answer means billing stops. With none it is asked again, wherever the page has gone since. The browser keeps the
  // key even so, as the start may reach the Front desk after its Cancel.
  end_or_cancel: (place, answer, asked) => {
    if (answer === null) {
      return { place, effects: [asking(asked, ASKED_AGAIN_AFTER)] };
    }
    return place.kind === "start" && place.cancelling === asked.host_key
      ? { place: { ...place, cancelling: null }, effects: [] }
      : unchanged(place);
  },
};

// What Start says.
interface StartShown {
  // Whom the session is with, null for anyone; and what tapping them opens, null until the Account is known.
  readonly group: { readonly name: string; readonly opens: StartOpen | null } | null;
  readonly speaks: string;
  // What is in the way of a start, if anything.
  readonly problem: string | null;
  readonly button:
    | { readonly kind: "google"; readonly clientId: string }
    | { readonly kind: "start"; readonly ready: boolean };
}

/** @public What Start says on `place`, signed in as `signIn`. */
export function startShown(place: PlaceOf<"start">, signIn: SignIn): StartShown {
  const shown = {
    speaks: spokenOn(place.speaks),
    problem: place.problem ?? inTheWay(place, signIn),
  };
  const notReady = { kind: "start", ready: false } as const;
  switch (signIn.kind) {
    // A page that keeps no sign-in mark is about to be told it is signed out.
    case "checking":
      return {
        ...shown,
        group: signIn.mark === null ? null : { name: signIn.group?.name ?? "your Group", opens: null },
        button: notReady,
      };
    case "signing_in":
      return { ...shown, group: null, button: notReady };
    case "signed_out":
      return { ...shown, group: null, button: { kind: "google", clientId: signIn.googleClientId } };
    case "signed_in": {
      const { group } = signIn;
      return {
        ...shown,
        group: {
          name: group?.name ?? "a new Group",
          opens: group === null || place.open === "new_group" ? "new_group" : "groups",
        },
        button: { kind: "start", ready: group !== null && place.speaks !== null && place.cancelling === null },
      };
    }
  }
}

// What is in the way of a start on `place`, signed in as `signIn`, in words, or null for nothing.
function inTheWay(place: PlaceOf<"start">, signIn: SignIn): string | null {
  if (place.cancelling !== null) {
    return "Ending your last session.";
  }
  switch (signIn.kind) {
    case "checking":
    case "signing_in":
      return signIn.silent ? stillUnreached : null;
    // Google's button says it.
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

/** @public The Account's Groups as Start offers them, none until known, and whether one is being made. */
export function groupsShown(signIn: SignIn): {
  readonly groups: readonly (Group & { readonly chosen: boolean })[];
  readonly making: boolean;
} {
  if (signIn.kind !== "signed_in") {
    return { groups: [], making: false };
  }
  const groups = signIn.groups.map((group) => ({ ...group, chosen: group.id === signIn.group?.id }));
  return { groups, making: signIn.makingGroup };
}

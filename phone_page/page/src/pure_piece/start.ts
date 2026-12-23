// Start: the sentence saying what will start, the way to start it, and what is in the way of it.
import { groupHeader, markHeader, signInHeader } from "../world/phone_link";
import type { GroupChosen } from "./account";
import { askingToEnd } from "./ending";
import { type AnswerHandlers, ASKED_AGAIN_AFTER, asking, stillUnreached } from "./front_desk";
import { inviteTo } from "./invitation";
import { askingProgress, startingUp } from "./joining";
import { chooseFirst, chosen, spokenOn } from "./languages";
import { type AccountRow, atStart, type GroupShown, type Place, type PlaceOf, type StartOpen } from "./place";
import type { SignIn } from "./sign_in";
import { paceAtFirst } from "./start_up";
import { assertShowing, type Handlers, type Step, unchanged } from "./step";

/** Something that happened to a session being started. */
export type StartHappening =
  // The person tapped Start session, once it was ready, when the page's own clock read `at`. The World made `mark` for this
  // start alone.
  | { readonly kind: "start_tapped"; readonly mark: string; readonly at: number }
  // The person tapped what opens Start's panel on `opens`, or shuts it.
  | { readonly kind: "panel_tapped"; readonly opens: StartOpen }
  // The person tapped `row` of their Account, which opens it in place of any other, or shuts it.
  | { readonly kind: "account_row_tapped"; readonly row: AccountRow }
  | GroupChosen;

/** What the page does on each. */
export const startHandlers: Handlers<StartHappening> = {
  start_tapped: (place, { mark, at }, signIn) => {
    assertShowing(place, "start");
    if (signIn.kind !== "signed_in" || signIn.group === null) {
      throw new Error("The person tapped Start session with no Group to start it for");
    }
    const { group } = signIn;
    const speaks = chosen(place.speaks);
    return {
      // How it is going is asked only once it is answered.
      place: startingUp({ speaks, mark, pace: paceAtFirst(at), hosting: true }).place,
      effects: [
        { kind: "keep_start", kept: JSON.stringify({ group, speaks } satisfies Kept) },
        // From now, so a page opened again before it is answered gets back to this start.
        { kind: "keep_mark", mark },
        asking("start_session", { [signInHeader]: signIn.mark, [groupHeader]: group.id, [markHeader]: mark }),
      ],
    };
  },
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
export const startAnswers: AnswerHandlers<"start_session" | "make_group", Place, Step> = {
  // The new Group is the one to start for, so what it was made in shuts.
  make_group: (place, answer) =>
    answer !== null && place.kind === "start" && (place.open === "groups" || place.open === "new_group")
      ? { place: { ...place, open: null }, effects: [] }
      : unchanged(place),
  start_session: (place, answer, { headers }) => {
    if (place.kind !== "starting_up" || headers[markHeader] !== place.mark) {
      // Cancelled since, it may have reached the Front desk after its Cancel, and its Host pays until it ends.
      const began = answer?.kind === "starting" && answer.hosting;
      return began ? { place, effects: [askingToEnd(answer.mark)] } : unchanged(place);
    }
    const { speaks, pace } = place;
    switch (answer?.kind) {
      // It may have begun all the same.
      case undefined:
        return { place: { ...place, silent: true }, effects: [askingProgress(place.mark, ASKED_AGAIN_AFTER)] };
      // The start, or the session already starting or live for the Group, which this page joins as a Guest's.
      case "starting": {
        const { mark, hosting } = answer;
        const waiting = startingUp({ speaks, mark, pace, hosting, inviting: inviteTo(answer) });
        return { place: waiting.place, effects: [{ kind: "keep_mark", mark }, ...waiting.effects] };
      }
      case "all_rooms_busy":
        return { place: atStart(speaks, allRoomsBusy), effects: [] };
      case "start_failed":
        return { place: atStart(speaks, answer.why), effects: [] };
    }
  },
};

// Why, when as many sessions as may run at once are starting or live.
const allRoomsBusy = "Every computer is busy. Try again in a few minutes.";

// What the phone keeps of its last start.
interface Kept {
  readonly group: GroupShown | null;
  readonly speaks: string | null;
}

/** The Group and My language of the last start, as the browser `kept` them, each null for none. */
export function readKept(kept: string | null): Kept {
  return kept === null ? { group: null, speaks: null } : (JSON.parse(kept) as Kept);
}

// What Start says.
interface StartShown {
  // Whom the session is with, null for anyone; and what tapping them opens, null until the Account's Groups are known.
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
      const none = signIn.groups?.length === 0;
      const opens = none || place.open === "new_group" ? "new_group" : "groups";
      return {
        ...shown,
        group: {
          name: signIn.group?.name ?? (none ? "a new Group" : "your Group"),
          opens: signIn.groups === null ? null : opens,
        },
        button: { kind: "start", ready: signIn.group !== null && place.speaks !== null && place.cancelling === null },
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
      if (signIn.groupsNote !== null) {
        return signIn.groupsNote;
      }
      if (signIn.groups?.length === 0) {
        return "Create a Group first.";
      }
      return place.speaks === null ? chooseFirst : null;
  }
}

/** @public The Account's Groups as Start offers them, none until known, and whether one is being made. */
export function groupsShown(signIn: SignIn): {
  readonly groups: readonly (GroupShown & { readonly chosen: boolean })[];
  readonly making: boolean;
} {
  if (signIn.kind !== "signed_in") {
    return { groups: [], making: false };
  }
  const groups = (signIn.groups ?? []).map((group) => ({ ...group, chosen: group.id === signIn.group?.id }));
  return { groups, making: signIn.makingGroup };
}

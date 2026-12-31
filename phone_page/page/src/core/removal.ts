import { type AnswerHandlers, type Asked, asking, UNREACHED } from "./front_desk";
import type { RemovalHappening } from "./happening";
import type { Place, PlaceOf, Removable } from "./place";
import type { SignedIn } from "./sign_in";
import { assertShowing, type Handlers, type Step, unchanged } from "./step";

export const removalHandlers: Handlers<RemovalHappening> = {
  removal_tapped: (place, { of }, signIn) => {
    assertShowing(place, "start");
    const { removal } = place;
    if (removal?.stage === "asking") {
      return unchanged(place);
    }
    if (removal === null || !isSame(removal.of, of)) {
      return { place: { ...place, removal: { of, stage: "waiting" } }, effects: [] };
    }
    if (signIn.kind !== "signed_in") {
      throw new Error(`The person removed something while ${signIn.kind}`);
    }
    return { place: { ...place, removal: { of, stage: "asking" } }, effects: [asking(askedFor(of, signIn))] };
  },
  elsewhere_tapped: (place) =>
    place.kind === "start" && place.removal?.stage !== "asking"
      ? { place: { ...place, removal: null }, effects: [] }
      : unchanged(place),
};

export const removalAnswers: AnswerHandlers<"remove_member" | "delete_voice", Place, Step> = {
  remove_member: removalAnswered,
  delete_voice: removalAnswered,
};

function removalAnswered(place: Place, answer: object | null): Step {
  return place.kind === "start" && place.removal?.stage === "asking"
    ? { place: { ...place, removal: answer === null ? { ...place.removal, stage: "unreached" } : null }, effects: [] }
    : unchanged(place);
}

function askedFor(of: Removable, { sign_in }: SignedIn): Asked<"remove_member" | "delete_voice"> {
  switch (of.kind) {
    case "delete_voice":
      return { kind: "delete_voice", sign_in, group: of.voice.group, voice: of.voice.id };
    case "remove_member":
    case "leave_group":
    case "delete_group": {
      const { group, account } = of.member;
      return { kind: "remove_member", sign_in, group, account, group_may_go: of.kind === "delete_group" };
    }
  }
}

function isSame(one: Removable, other: Removable): boolean {
  if (one.kind === "delete_voice") {
    return other.kind === "delete_voice" && one.voice.group === other.voice.group && one.voice.id === other.voice.id;
  }
  return (
    one.kind === other.kind && one.member.group === other.member.group && one.member.account === other.member.account
  );
}

export interface RemovalShown {
  readonly of: Removable;
  readonly says: string;
  readonly stage: "offered" | "waiting" | "asking";
  readonly note: string | null;
}

export interface NameShown {
  readonly id: string | number;
  readonly name: string;
  readonly removal: RemovalShown;
}

export function removalShown({ removal }: PlaceOf<"start">, of: Removable): RemovalShown {
  const stage = removal !== null && isSame(removal.of, of) ? removal.stage : "offered";
  const unreached = stage === "unreached";
  return { of, says: removes(of), stage: unreached ? "waiting" : stage, note: unreached ? UNREACHED : null };
}

function removes(of: Removable): string {
  switch (of.kind) {
    case "delete_voice":
      return `Delete ${of.voice.name}`;
    case "remove_member":
      return `Remove ${of.member.name}`;
    case "leave_group":
      return "Leave Group";
    case "delete_group":
      return "Delete Group";
  }
}

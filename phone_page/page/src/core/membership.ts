import { type AnswerHandlers, type AnswerTo, asking, unreached } from "./front_desk";
import type { MembershipHappening } from "./happening";
import type { Membership, Place, PlaceOf } from "./place";
import type { SignInState } from "./sign_in";
import { type Handlers, type Step, unchanged } from "./step";

export const membershipHandlers: Handlers<MembershipHappening> = {
  become_member_tapped: (place, _, signIn) => {
    if (place.kind !== "in_session" || signIn.kind !== "signed_in") {
      throw new Error(`The page got a happening for Become a Member while showing ${place.kind}, ${signIn.kind}`);
    }
    if (place.membership?.kind !== "offered" && place.membership?.kind !== "refused") {
      return unchanged(place);
    }
    return {
      place: { ...place, membership: { kind: "asking" } },
      effects: [asking({ kind: "become_a_member", sign_in: signIn.sign_in, guest_key: place.key })],
    };
  },
};

export const membershipAnswers: AnswerHandlers<"become_a_member", Place, Step> = {
  become_a_member: (place, answer) =>
    place.kind === "in_session" && place.membership?.kind === "asking"
      ? { place: { ...place, membership: afterAsked(answer) }, effects: [] }
      : unchanged(place),
};

function afterAsked(answer: AnswerTo<"become_a_member"> | null): Membership {
  switch (answer?.kind) {
    case undefined:
      return { kind: "refused", why: unreached };
    case "membership_refused":
      return { kind: "refused", why: answer.why };
    case "became_a_member":
      return { kind: "member", group: answer.group.name };
    case "signed_out":
      return { kind: "offered" };
  }
}

export const membershipOffer =
  "Become a Member to host this Group's sessions too. You don't need to be one for the Group to remember your voice.";

export function membershipShown(place: {
  readonly membership: Membership | null;
}): { readonly kind: Membership["kind"]; readonly note: string | null } | null {
  const membership = place.membership;
  switch (membership?.kind) {
    case undefined:
      return null;
    case "offered":
      return { kind: "offered", note: null };
    case "asking":
      return { kind: "asking", note: "Joining" };
    case "refused":
      return { kind: "refused", note: membership.why };
    case "member":
      return { kind: "member", note: `You're a Member of ${membership.group}. It's on your Start now.` };
  }
}

export function mayBecomeAMember({ membership }: PlaceOf<"in_session">, signIn: SignInState): boolean {
  return signIn.kind === "signed_in" && (membership?.kind === "offered" || membership?.kind === "refused");
}

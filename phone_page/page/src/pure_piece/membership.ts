// Becoming a Member of the session's Group, from a Guest's page in it or just after its end.
import { inviteHeader, sessionAddressHeader, signInHeader } from "../world/phone_link";
import { type AnswerHandlers, asking, unreached } from "./front_desk";
import type { Membership, Place } from "./place";
import { type Handlers, type Step, unchanged } from "./step";

/** Something that happened to a Guest's membership of the session's Group. */
export type MembershipHappening =
  // A signed-in Guest tapped to become a Member of the session's Group.
  { readonly kind: "become_member_tapped" };

/** The offer to a Guest let into a session, or just too late for it, as the Front desk's answer shows it. */
export function offeredTo({
  session_address,
  invite,
}: {
  readonly session_address: string;
  readonly invite: string;
}): Membership {
  return { kind: "offered", of: { sessionAddress: session_address, invite } };
}

/** What the page does on each. */
export const membershipHandlers: Handlers<MembershipHappening> = {
  become_member_tapped: (place, _, signIn) => {
    if ((place.kind !== "in_session" && place.kind !== "session_ended") || signIn.kind !== "signed_in") {
      throw new Error(`The page got a happening for Become a Member while showing ${place.kind}, ${signIn.kind}`);
    }
    const membership = place.membership;
    if (membership === null || (membership.kind !== "offered" && membership.kind !== "refused")) {
      return unchanged(place);
    }
    const { of } = membership;
    const headers = {
      [signInHeader]: signIn.mark,
      [sessionAddressHeader]: of.sessionAddress,
      [inviteHeader]: of.invite,
    };
    return {
      place: { ...place, membership: { kind: "asking", of } },
      effects: [asking("become_a_member", headers)],
    };
  },
};

/** What the page does on each answer. */
export const membershipAnswers: AnswerHandlers<"become_a_member", Place, Step> = {
  become_a_member: (place, answer) => {
    if ((place.kind !== "in_session" && place.kind !== "session_ended") || place.membership?.kind !== "asking") {
      return unchanged(place);
    }
    const { of } = place.membership;
    const membership: Membership =
      answer?.kind === "became_a_member"
        ? { kind: "member", of, name: answer.name }
        : { kind: "refused", of, why: answer?.why ?? unreached };
    return { place: { ...place, membership }, effects: [] };
  },
};

/** What becoming a Member offers, in words. */
export const membershipOffer =
  "Become a Member to host this Group's sessions too. Your voice is recognised either way.";

/** @public What Become a Member on `place` shows: the offer, or how asking went. Null on the Host's page. */
export function membershipShown(place: {
  readonly membership: Membership | null;
}): { readonly kind: Membership["kind"]; readonly text: string } | null {
  const membership = place.membership;
  switch (membership?.kind) {
    case undefined:
      return null;
    case "offered":
      return {
        kind: "offered",
        text: membershipOffer,
      };
    case "asking":
      return { kind: "asking", text: "Joining" };
    case "refused":
      return { kind: "refused", text: membership.why };
    case "member":
      return { kind: "member", text: `You're a Member of ${membership.name}. It's on your Start now.` };
  }
}

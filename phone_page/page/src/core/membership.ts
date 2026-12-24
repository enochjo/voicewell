// Becoming a Member of the session's Group, from a Guest's page in it or just after its end.
import { type AnswerHandlers, type AnswerTo, asking, unreached } from "./front_desk";
import type { Place } from "./place";
import { type Handlers, type Step, unchanged } from "./step";

/** Something that happened to a Guest's membership of the session's Group. */
export type MembershipHappening =
  // A signed-in Guest tapped to become a Member of the session's Group.
  { readonly kind: "become_member_tapped" };

/** How a Guest stands with their session's Group. A refused one, `why` in words, may ask again. */
export type Membership =
  | { readonly kind: "offered" }
  | { readonly kind: "asking" }
  | { readonly kind: "refused"; readonly why: string }
  | { readonly kind: "member"; readonly group: string };

/** What the page does on each. */
export const membershipHandlers: Handlers<MembershipHappening> = {
  become_member_tapped: (place, _, signIn) => {
    if ((place.kind !== "in_session" && place.kind !== "session_ended") || signIn.kind !== "signed_in") {
      throw new Error(`The page got a happening for Become a Member while showing ${place.kind}, ${signIn.kind}`);
    }
    if (place.membership?.kind !== "offered" && place.membership?.kind !== "refused") {
      return unchanged(place);
    }
    return {
      place: { ...place, membership: { kind: "asking" } },
      // A Guest's page got in with the Guests' key.
      effects: [asking({ kind: "become_a_member", sign_in: signIn.sign_in, guest_key: place.key })],
    };
  },
};

/** What the page does on each answer. */
export const membershipAnswers: AnswerHandlers<"become_a_member", Place, Step> = {
  become_a_member: (place, answer) =>
    (place.kind === "in_session" || place.kind === "session_ended") && place.membership?.kind === "asking"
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
    // Google's button takes the place of the one tapped.
    case "signed_out":
      return { kind: "offered" };
  }
}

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
      return { kind: "member", text: `You're a Member of ${membership.group}. It's on your Start now.` };
  }
}

import { type AnswerTo, asking, UNREACHED } from "./front_desk";
import type { MembershipHappening } from "./happening";
import { type PageHeld, pageIn, placeIn } from "./held";
import { changes, type StepTo, standing, stays } from "./machine";
import {
  type Membership,
  type MembershipAt,
  membershipAsked,
  membershipGiven,
  membershipOfferedAgain,
  membershipRefused,
} from "./offer";
import { accountIn, type GoogleButtonShown, googleButtonIn, type SignInState } from "./sign_in";
import { type Handlers, mayComeLate, onlyHappensAt, type PlaceAnswers } from "./step";

export const membershipHandlers: Handlers<MembershipHappening> = {
  become_member_tapped: onlyHappensAt({
    in_session: (place, _, signIn) => {
      const { sign_in } = standing(signIn, "signed_in");
      const ask = asking({ kind: "become_a_member", sign_in, guest_key: place.session.guest_key });
      return changes(place, { membership: membershipAsked(standing(place.membership, "offered", "refused"), ask) }, []);
    },
  }),
};

export const membershipAnswers: PlaceAnswers<"become_a_member"> = {
  become_a_member: mayComeLate({
    in_session: (place, answer) => {
      const { membership } = place;
      switch (membership?.kind) {
        case "asking":
          return changes(place, { membership: afterAsked(membership, answer) }, []);
        case "offered":
        case "refused":
        case "member":
        case undefined:
          return stays(place, []);
      }
    },
  }),
};

function afterAsked(
  asked: MembershipAt<"asking">,
  answer: AnswerTo<"become_a_member"> | null,
): StepTo<MembershipAt<"refused" | "member" | "offered">> {
  switch (answer?.kind) {
    case undefined:
      return membershipRefused(asked, UNREACHED);
    case "membership_refused":
      return membershipRefused(asked, answer.why);
    case "became_a_member":
      return membershipGiven(asked, answer.group.name);
    case "signed_out":
      return membershipOfferedAgain(asked);
  }
}

const OFFER =
  "Become a Member to host this Group's sessions too. You don't need to be one for the Group to remember your voice.";

type MembershipButton = GoogleButtonShown | { readonly kind: "become_a_member"; readonly ready: boolean };

export interface MembershipShown {
  readonly offer: string;
  readonly note: string | null;
  readonly button: MembershipButton | null;
}

export function membershipShown(page: PageHeld): MembershipShown | null {
  const { membership } = placeIn(page, "in_session");
  return membership === null
    ? null
    : { offer: OFFER, note: noteOn(membership), button: buttonFor(membership, pageIn(page).signIn) };
}

function noteOn(membership: Membership): string | null {
  switch (membership.kind) {
    case "offered":
      return null;
    case "asking":
      return "Joining";
    case "refused":
      return membership.why;
    case "member":
      return `You're a Member of ${membership.group}. It's on your Start now.`;
  }
}

function buttonFor(membership: Membership, signIn: SignInState): MembershipButton | null {
  switch (membership.kind) {
    case "member":
      return null;
    case "offered":
    case "refused":
      return googleButtonIn(signIn) ?? { kind: "become_a_member", ready: accountIn(signIn) !== null };
    case "asking":
      return googleButtonIn(signIn) ?? { kind: "become_a_member", ready: false };
  }
}
